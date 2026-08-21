"""Map both raw datasets onto one unified historical-claims schema.

Unified columns:
  claim_id, source, peril_type, claim_value, outcome, fraud_flag, severity, year, region

Honest-mapping notes (also surfaced in README):
- Auto dataset has no settlement outcome column; fraud_reported=Y is treated as
  an adverse outcome proxy, N as paid.
- NFIP has no fraud labels -> fraud_flag='unknown'; outcome is paid / zero_paid
  from real payout amounts.
- Peril buckets are coarse: NFIP causeOfDamage codes map to flood/storm; all
  auto claims are motor.
"""
import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).resolve().parents[1] / "data"

# OpenFEMA causeOfDamage codes (v2 data dictionary)
NFIP_CAUSE_MAP = {
    "0": "flood", "1": "flood", "2": "flood", "3": "flood",
    "4": "storm", "7": "storm", "8": "flood", "9": "flood",
    "A": "storm", "B": "flood", "C": "flood", "D": "other",
}


def severity_bucket(series: pd.Series) -> pd.Series:
    q1, q2 = series.quantile([0.33, 0.66])
    return series.apply(lambda v: "minor" if v <= q1 else ("moderate" if v <= q2 else "major"))


def build_auto() -> pd.DataFrame:
    df = pd.read_csv(DATA_DIR / "raw_auto.csv")
    out = pd.DataFrame({
        "claim_id": "AUTO-" + df.index.astype(str),
        "source": "auto_fraud_kaggle",
        "peril_type": "motor",
        "claim_value": df["total_claim_amount"].astype(float),
        "outcome": df["fraud_reported"].map({"Y": "adverse", "N": "paid"}),
        "fraud_flag": df["fraud_reported"],
        "severity": df["incident_severity"].map({
            "Trivial Damage": "minor", "Minor Damage": "minor",
            "Major Damage": "moderate", "Total Loss": "major",
        }).fillna("moderate"),
        "year": pd.to_datetime(df["incident_date"]).dt.year,
        "region": df["incident_state"],
    })
    return out


def build_nfip() -> pd.DataFrame:
    records = json.loads((DATA_DIR / "raw_nfip.json").read_text())
    df = pd.DataFrame(records)
    paid = df["amountPaidOnBuildingClaim"].fillna(0) + df["amountPaidOnContentsClaim"].fillna(0)
    damage = df["buildingDamageAmount"].fillna(0) + df["contentsDamageAmount"].fillna(0)
    claim_value = damage.where(damage > 0, paid)
    out = pd.DataFrame({
        "claim_id": "NFIP-" + df.index.astype(str),
        "source": "fema_nfip",
        "peril_type": df["causeOfDamage"].astype(str).str.strip().map(NFIP_CAUSE_MAP).fillna("flood"),
        "claim_value": claim_value.astype(float),
        "outcome": (paid > 0).map({True: "paid", False: "zero_paid"}),
        "fraud_flag": "unknown",
        "severity": None,
        "year": df["yearOfLoss"],
        "region": df["state"],
    })
    out = out[out["claim_value"] > 0].reset_index(drop=True)
    out["severity"] = severity_bucket(out["claim_value"])
    return out


if __name__ == "__main__":
    unified = pd.concat([build_auto(), build_nfip()], ignore_index=True)
    dest = DATA_DIR / "historical_claims.csv"
    unified.to_csv(dest, index=False)
    print(f"rows: {len(unified)} -> {dest}")
    print("\nperil distribution:")
    print(unified["peril_type"].value_counts().to_string())
    print("\noutcome distribution:")
    print(unified["outcome"].value_counts().to_string())
    print("\nfraud labels:")
    print(unified["fraud_flag"].value_counts().to_string())
