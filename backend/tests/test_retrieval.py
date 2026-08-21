import pandas as pd
import pytest

from app import retrieval
from app.retrieval import case_stats, find_similar


@pytest.fixture(autouse=True)
def fake_dataset(monkeypatch):
    rows = []
    for i in range(50):
        rows.append(dict(claim_id=f"AUTO-{i}", source="auto_fraud_kaggle", peril_type="motor",
                         claim_value=5000 + i * 200, outcome="paid" if i % 4 else "adverse",
                         fraud_flag="Y" if i % 4 == 0 else "N", severity="minor",
                         year=2020, region="OH"))
    for i in range(50):
        rows.append(dict(claim_id=f"NFIP-{i}", source="fema_nfip", peril_type="flood",
                         claim_value=20000 + i * 1000, outcome="paid" if i % 3 else "zero_paid",
                         fraud_flag="unknown", severity="major", year=2021, region="FL"))
    df = pd.DataFrame(rows)
    original = retrieval._load
    original.cache_clear()
    monkeypatch.setattr(retrieval, "_load", lambda: df)
    yield
    original.cache_clear()


def test_motor_matches_motor_only():
    cases = find_similar("motor", 8000)
    assert cases
    assert all(c.peril_type == "motor" for c in cases)


def test_storm_matches_weather_bucket():
    cases = find_similar("storm", 40000)
    assert cases
    assert all(c.peril_type in ("storm", "flood", "hail") for c in cases)


def test_value_banding_prefers_similar_values():
    cases = find_similar("motor", 6000, top_k=10)
    assert all(3000 <= c.claim_value <= 12000 for c in cases)


def test_stats_shape():
    cases = find_similar("motor", 8000)
    s = case_stats(cases)
    assert s["count"] == len(cases)
    assert s["median_value"] > 0
    assert s["fraud_labeled_count"] > 0
    assert 0 <= s["fraud_rate_among_labeled"] <= 1


def test_stats_empty():
    assert case_stats([]) == {"count": 0}
