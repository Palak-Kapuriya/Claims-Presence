"""Deterministic confidence scoring.

Every routing / risk decision gets a calculated percentage built from four
visible factors - never a self-reported label from the model:

  data_completeness   (0.30)  populated + non-vague FNOL/history fields
  historical_agreement(0.35)  proportion of similar real cases whose outcome
                              aligns with the proposed decision (Laplace
                              smoothed, small-sample penalty)
  internal_consistency(0.20)  named cross-checks between risk, estimate,
                              history; each conflict deducts
  red_flag_density    (0.15)  mechanical deduction per unresolved red flag
"""
from .schemas import (ConfidenceBreakdown, ConfidenceFactor, FNOL,
                      RiskAssessment, SettlementEstimate, SimilarCase)

WEIGHTS = {
    "data_completeness": 0.30,
    "historical_agreement": 0.35,
    "internal_consistency": 0.20,
    "red_flag_density": 0.15,
}

SMALL_SAMPLE_K = 10

# which historical outcomes count as "aligned" with each routing decision
ALIGNED_OUTCOMES = {
    "auto_proceed": {"paid"},
    "request_info": {"paid", "zero_paid"},
    "route_to_investigation": {"adverse", "zero_paid"},
    "escalate": {"adverse", "zero_paid"},
}


def data_completeness(fnol: FNOL, history_fields_present: int, history_fields_total: int) -> ConfidenceFactor:
    required = list(fnol.REQUIRED)
    filled = [f for f in required if getattr(fnol, f) not in (None, "")]
    vague = [f for f in fnol.vague_fields if f in filled]
    # vague fields count half
    fnol_score = (len(filled) - 0.5 * len(vague)) / len(required)
    hist_score = history_fields_present / history_fields_total if history_fields_total else 1.0
    score = max(0.0, min(1.0, 0.7 * fnol_score + 0.3 * hist_score))
    parts = [f"{len(filled)}/{len(required)} FNOL fields filled"]
    if vague:
        parts.append(f"{len(vague)} vague ({', '.join(vague)})")
    parts.append(f"history {history_fields_present}/{history_fields_total}")
    return ConfidenceFactor(name="data_completeness", score=round(score, 3),
                            weight=WEIGHTS["data_completeness"], evidence=" · ".join(parts))


def historical_agreement(similar: list[SimilarCase], decision: str) -> ConfidenceFactor:
    k = len(similar)
    if k == 0:
        return ConfidenceFactor(name="historical_agreement", score=0.5,
                                weight=WEIGHTS["historical_agreement"],
                                evidence="no comparable cases found - neutral 50%")
    aligned_set = ALIGNED_OUTCOMES.get(decision, {"paid"})
    aligned = sum(1 for c in similar if c.outcome in aligned_set)
    # Laplace smoothing
    score = (aligned + 1) / (k + 2)
    evidence = f"{aligned}/{k} similar cases had aligned outcomes"
    if k < SMALL_SAMPLE_K:
        score *= 0.85
        evidence += f" · small-sample penalty (only {k} comparable cases)"
    return ConfidenceFactor(name="historical_agreement", score=round(score, 3),
                            weight=WEIGHTS["historical_agreement"], evidence=evidence)


def internal_consistency(fnol: FNOL, risk: RiskAssessment | None,
                         estimate: SettlementEstimate | None,
                         history_fraud_flags: list[str]) -> ConfidenceFactor:
    conflicts: list[str] = []
    if estimate and fnol.estimated_value:
        if estimate.value_mismatch_flag:
            conflicts.append("claimant estimate diverges from settlement range")
        mid = (estimate.range_low + estimate.range_high) / 2
        if risk and risk.severity.level == "low" and mid > 2 * fnol.estimated_value:
            conflicts.append("low severity but settlement midpoint >2x claimant estimate")
    if risk and history_fraud_flags and risk.fraud_likelihood.level == "low":
        conflicts.append("history has fraud flags but fraud likelihood scored low")
    if risk and estimate and risk.severity.level == "high" and estimate.range_high < 1000:
        conflicts.append("high severity but trivial settlement range")
    score = max(0.0, 1.0 - 0.25 * len(conflicts))
    evidence = "no conflicts found" if not conflicts else "; ".join(conflicts)
    return ConfidenceFactor(name="internal_consistency", score=round(score, 3),
                            weight=WEIGHTS["internal_consistency"], evidence=evidence)


def red_flag_density(unresolved_flags: list[str]) -> ConfidenceFactor:
    n = len(unresolved_flags)
    score = max(0.0, 1.0 - 0.2 * n)
    evidence = "no unresolved red flags" if n == 0 else f"{n} unresolved red flag(s)"
    return ConfidenceFactor(name="red_flag_density", score=round(score, 3),
                            weight=WEIGHTS["red_flag_density"], evidence=evidence)


def combine(factors: list[ConfidenceFactor]) -> ConfidenceBreakdown:
    total = sum(f.score * f.weight for f in factors)
    weight_sum = sum(f.weight for f in factors)
    pct = round(100 * total / weight_sum, 1) if weight_sum else 0.0
    return ConfidenceBreakdown(percentage=pct, factors=factors)


def score_decision(fnol: FNOL, similar: list[SimilarCase], decision: str,
                   risk: RiskAssessment | None = None,
                   estimate: SettlementEstimate | None = None,
                   history_fraud_flags: list[str] | None = None,
                   unresolved_flags: list[str] | None = None,
                   history_fields_present: int = 3, history_fields_total: int = 3) -> ConfidenceBreakdown:
    factors = [
        data_completeness(fnol, history_fields_present, history_fields_total),
        historical_agreement(similar, decision),
        internal_consistency(fnol, risk, estimate, history_fraud_flags or []),
        red_flag_density(unresolved_flags if unresolved_flags is not None
                         else (risk.red_flags if risk else [])),
    ]
    return combine(factors)
