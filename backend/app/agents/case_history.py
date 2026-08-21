"""Case History Agent - policy record lookup + similar real cases.

Retrieval and the policyholder record are deterministic; the LLM only writes
the plain-language summary from data it is handed.
"""
import hashlib
import random

from pydantic import BaseModel

from ..llm import call_structured
from ..retrieval import case_stats, find_similar
from ..schemas import CaseHistoryResult, FNOL, PolicyholderRecord

SYSTEM = """You are the Case History Agent. You receive a policyholder's record and
statistics about similar past claims. Write a short plain-language summary (4-6
sentences) for downstream claims agents: tenure, prior claim behaviour, any fraud
flags, and what the similar-case statistics suggest about claims like this one.
State facts only from the provided data."""


class HistorySummary(BaseModel):
    summary: str
    agent_reasoning: str


def synthesize_policyholder(policy_number: str) -> PolicyholderRecord:
    """Deterministic synthetic record seeded by policy number (no real PII)."""
    seed = int(hashlib.sha256(policy_number.encode()).hexdigest(), 16) % (2 ** 32)
    rng = random.Random(seed)
    tenure = rng.randint(1, 25)
    n_prior = rng.choices([0, 1, 2, 3, 5], weights=[35, 30, 20, 10, 5])[0]
    perils = ["motor", "storm", "flood", "hail", "other"]
    prior = [{
        "year": 2026 - rng.randint(1, min(tenure, 10)),
        "peril_type": rng.choice(perils),
        "value": rng.randint(1, 40) * 1000,
        "outcome": rng.choices(["paid", "denied", "withdrawn"], weights=[75, 15, 10])[0],
    } for _ in range(n_prior)]
    flags = []
    if rng.random() < 0.12:
        flags.append("prior claim referred to fraud review (not upheld)" if rng.random() < 0.6
                     else "inconsistent documentation on a prior claim")
    return PolicyholderRecord(policy_number=policy_number, tenure_years=tenure,
                              prior_claims=prior, fraud_flags=flags)


def run(fnol: FNOL) -> tuple[CaseHistoryResult, str]:
    policyholder = synthesize_policyholder(fnol.policy_number or "UNKNOWN")
    similar = find_similar(fnol.peril_type or "other", fnol.estimated_value or 0)
    stats = case_stats(similar)
    user = (f"Policyholder record:\n{policyholder.model_dump_json()}\n\n"
            f"Similar past cases statistics (from a real public claims dataset):\n{stats}\n\n"
            f"The current claim is a {fnol.peril_type} claim, claimant estimate "
            f"${fnol.estimated_value}.")
    out = call_structured(SYSTEM, user, HistorySummary)
    result = CaseHistoryResult(policyholder=policyholder, summary=out.summary,
                               similar_cases=similar, similar_case_stats=stats)
    return result, out.agent_reasoning
