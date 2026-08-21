"""Similar-case lookup over the unified real historical dataset."""
from functools import lru_cache
from pathlib import Path

import pandas as pd

from .schemas import SimilarCase

DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "historical_claims.csv"

# coarse peril buckets: weather property perils match against each other
PERIL_BUCKETS = {
    "storm": {"storm", "flood", "hail"},
    "flood": {"flood", "storm"},
    "hail": {"storm", "hail", "flood"},
    "bushfire": {"storm", "flood"},   # nearest weather-property proxy, documented
    "motor": {"motor"},
    "other": {"motor", "flood", "storm", "other"},
}

TOP_K = 30


@lru_cache(maxsize=1)
def _load() -> pd.DataFrame:
    return pd.read_csv(DATA_PATH)


def find_similar(peril_type: str, claim_value: float, top_k: int = TOP_K) -> list[SimilarCase]:
    df = _load()
    bucket = PERIL_BUCKETS.get(peril_type, {peril_type})
    candidates = df[df["peril_type"].isin(bucket)].copy()
    if claim_value and claim_value > 0:
        banded = candidates[(candidates["claim_value"] >= 0.5 * claim_value)
                            & (candidates["claim_value"] <= 2.0 * claim_value)]
        if len(banded) >= 5:
            candidates = banded
        candidates["distance"] = (candidates["claim_value"] - claim_value).abs()
        candidates = candidates.sort_values("distance")
    # exact-peril matches rank before bucket-proxy matches
    candidates["peril_rank"] = (candidates["peril_type"] != peril_type).astype(int)
    candidates = candidates.sort_values(["peril_rank"] + (["distance"] if "distance" in candidates else []),
                                        kind="stable")
    rows = candidates.head(top_k)
    return [
        SimilarCase(
            claim_id=r.claim_id, source=r.source, peril_type=r.peril_type,
            claim_value=float(r.claim_value), outcome=r.outcome,
            fraud_flag=str(r.fraud_flag), severity=str(r.severity),
            year=int(r.year) if pd.notna(r.year) else None,
            region=str(r.region) if pd.notna(r.region) else None,
        )
        for r in rows.itertuples()
    ]


def case_stats(cases: list[SimilarCase]) -> dict:
    if not cases:
        return {"count": 0}
    values = sorted(c.claim_value for c in cases)
    n = len(values)
    fraud_labeled = [c for c in cases if c.fraud_flag in ("Y", "N")]
    return {
        "count": n,
        "median_value": values[n // 2],
        "p25_value": values[n // 4],
        "p75_value": values[(3 * n) // 4],
        "outcomes": {o: sum(1 for c in cases if c.outcome == o)
                     for o in {c.outcome for c in cases}},
        "fraud_labeled_count": len(fraud_labeled),
        "fraud_rate_among_labeled": (
            round(sum(1 for c in fraud_labeled if c.fraud_flag == "Y") / len(fraud_labeled), 3)
            if fraud_labeled else None),
    }
