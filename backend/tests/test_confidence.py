from app.confidence import (combine, data_completeness, historical_agreement,
                            internal_consistency, red_flag_density, score_decision)
from app.schemas import (FNOL, RiskAssessment, ScoredLevel, SettlementEstimate,
                         SimilarCase)


def make_fnol(**over):
    base = dict(policy_number="PN-1", peril_type="motor", incident_date="2026-08-01",
                location="Sydney NSW", damage_description="rear-end collision, bumper crushed",
                estimated_value=8000.0)
    base.update(over)
    return FNOL(**base)


def make_case(outcome="paid", fraud="N", value=8000.0):
    return SimilarCase(claim_id="X", source="auto_fraud_kaggle", peril_type="motor",
                       claim_value=value, outcome=outcome, fraud_flag=fraud, severity="minor")


def test_completeness_full_fnol():
    f = data_completeness(make_fnol(), 3, 3)
    assert f.score == 1.0


def test_completeness_missing_and_vague_lower_score():
    full = data_completeness(make_fnol(), 3, 3).score
    missing = data_completeness(make_fnol(estimated_value=None), 3, 3).score
    vague = data_completeness(make_fnol(vague_fields=["location"]), 3, 3).score
    assert missing < full
    assert vague < full
    assert "vague" in data_completeness(make_fnol(vague_fields=["location"]), 3, 3).evidence


def test_agreement_strong_vs_contradicted():
    strong = historical_agreement([make_case("paid")] * 20, "auto_proceed")
    weak = historical_agreement([make_case("adverse", "Y")] * 20, "auto_proceed")
    assert strong.score > 0.85
    assert weak.score < 0.15
    assert "20/20" in strong.evidence


def test_agreement_small_sample_penalty():
    small = historical_agreement([make_case("paid")] * 4, "auto_proceed")
    big = historical_agreement([make_case("paid")] * 40, "auto_proceed")
    assert small.score < big.score
    assert "small-sample" in small.evidence


def test_agreement_empty_neutral():
    f = historical_agreement([], "auto_proceed")
    assert f.score == 0.5


def test_consistency_conflicts_deduct():
    risk = RiskAssessment(severity=ScoredLevel(level="low", reasoning="r"),
                          fraud_likelihood=ScoredLevel(level="low", reasoning="r"),
                          urgency=ScoredLevel(level="low", reasoning="r"), red_flags=[])
    est = SettlementEstimate(range_low=30000, range_high=50000, reasoning="r",
                             value_mismatch_flag=True, value_mismatch_note="n")
    f = internal_consistency(make_fnol(estimated_value=8000), risk, est, ["prior fraud"])
    assert f.score <= 0.25
    assert "diverges" in f.evidence


def test_consistency_clean():
    f = internal_consistency(make_fnol(), None, None, [])
    assert f.score == 1.0
    assert f.evidence == "no conflicts found"


def test_red_flags_mechanical():
    assert red_flag_density([]).score == 1.0
    assert red_flag_density(["a", "b"]).score == 0.6
    assert red_flag_density(["a"] * 6).score == 0.0


def test_combine_weighted_and_bounded():
    b = score_decision(make_fnol(), [make_case("paid")] * 20, "auto_proceed")
    assert 0 <= b.percentage <= 100
    assert len(b.factors) == 4
    assert abs(sum(f.weight for f in b.factors) - 1.0) < 1e-9


def test_bad_case_scores_lower_than_clean_case():
    clean = score_decision(make_fnol(), [make_case("paid")] * 20, "auto_proceed")
    risk = RiskAssessment(severity=ScoredLevel(level="low", reasoning="r"),
                          fraud_likelihood=ScoredLevel(level="low", reasoning="r"),
                          urgency=ScoredLevel(level="low", reasoning="r"),
                          red_flags=["late report", "no police report", "prior claims"])
    bad = score_decision(make_fnol(estimated_value=None, vague_fields=["location"]),
                         [make_case("adverse", "Y")] * 8, "auto_proceed", risk=risk,
                         history_fraud_flags=["prior fraud"])
    assert bad.percentage < clean.percentage - 25
