"""Download the two real public datasets backing case-history lookups.

1. Kaggle auto-insurance fraud dataset (GitHub mirror) - 1,000 motor claims
   with real fraud labels.
2. FEMA NFIP redacted flood claims via the OpenFEMA API - real flood/storm
   property claims with real payout amounts.
"""
import sys
from pathlib import Path

import httpx

DATA_DIR = Path(__file__).resolve().parents[1] / "data"
AUTO_URL = "https://raw.githubusercontent.com/mwitiderrick/insurancedata/master/insurance_claims.csv"
NFIP_URL = "https://www.fema.gov/api/open/v2/FimaNfipClaims"
NFIP_FIELDS = [
    "id", "dateOfLoss", "yearOfLoss", "state", "causeOfDamage",
    "waterDepth", "amountPaidOnBuildingClaim", "amountPaidOnContentsClaim",
    "buildingDamageAmount", "contentsDamageAmount", "floodEvent", "occupancyType",
]
NFIP_PAGES = 10
NFIP_PAGE_SIZE = 1000


def fetch_auto() -> None:
    out = DATA_DIR / "raw_auto.csv"
    r = httpx.get(AUTO_URL, timeout=60, follow_redirects=True)
    r.raise_for_status()
    out.write_bytes(r.content)
    lines = r.text.count("\n")
    print(f"auto: {lines} lines -> {out}")


def fetch_nfip() -> None:
    import json
    out = DATA_DIR / "raw_nfip.json"
    records = []
    with httpx.Client(timeout=120) as client:
        for page in range(NFIP_PAGES):
            params = {
                "$select": ",".join(NFIP_FIELDS),
                "$filter": "yearOfLoss ge 2015",
                "$top": str(NFIP_PAGE_SIZE),
                "$skip": str(page * NFIP_PAGE_SIZE),
            }
            r = client.get(NFIP_URL, params=params)
            r.raise_for_status()
            batch = r.json().get("FimaNfipClaims", [])
            records.extend(batch)
            print(f"nfip page {page + 1}/{NFIP_PAGES}: +{len(batch)} (total {len(records)})")
            if len(batch) < NFIP_PAGE_SIZE:
                break
    out.write_text(json.dumps(records))
    print(f"nfip: {len(records)} records -> {out}")


if __name__ == "__main__":
    DATA_DIR.mkdir(exist_ok=True)
    fetch_auto()
    fetch_nfip()
    print("done")
    sys.exit(0)
