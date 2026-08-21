"""In-memory claim store with JSON snapshots so paused claims survive restart."""
import json
import threading
import time
from pathlib import Path
from typing import Any, Optional

from .schemas import FNOL

STORE_DIR = Path(__file__).resolve().parents[1] / "claim_store"
STORE_DIR.mkdir(exist_ok=True)

_lock = threading.Lock()


class ClaimState:
    def __init__(self, claim_id: str, fnol: FNOL):
        self.claim_id = claim_id
        self.fnol = fnol
        self.status = "created"      # created | running | awaiting_investigator |
                                     # awaiting_adjuster | needs_info | completed | failed
        self.events: list[dict] = []
        self.results: dict[str, Any] = {}   # stage name -> serialized output
        self.error: Optional[str] = None

    def emit(self, event_type: str, agent: str | None = None, payload: Any = None) -> None:
        self.events.append({
            "type": event_type, "agent": agent, "payload": payload,
            "ts": time.time(), "seq": len(self.events),
        })
        self.save()

    def to_dict(self) -> dict:
        return {
            "claim_id": self.claim_id,
            "fnol": self.fnol.model_dump(),
            "status": self.status,
            "events": self.events,
            "results": self.results,
            "error": self.error,
        }

    def save(self) -> None:
        (STORE_DIR / f"{self.claim_id}.json").write_text(
            json.dumps(self.to_dict(), default=str))

    @classmethod
    def from_dict(cls, d: dict) -> "ClaimState":
        cs = cls(d["claim_id"], FNOL(**d["fnol"]))
        cs.status = d["status"]
        cs.events = d["events"]
        cs.results = d["results"]
        cs.error = d.get("error")
        return cs


class IntakeSession:
    def __init__(self, session_id: str):
        self.session_id = session_id
        self.messages: list[dict] = []   # {role, content}
        self.fnol = FNOL()
        self.complete = False
        self.claim_id: Optional[str] = None


claims: dict[str, ClaimState] = {}
sessions: dict[str, IntakeSession] = {}
_claim_counter = {"n": 0}


def new_claim_id() -> str:
    with _lock:
        _claim_counter["n"] += 1
        return f"CLM-2026-{_claim_counter['n']:04d}"


def register(claim: ClaimState) -> None:
    claims[claim.claim_id] = claim
    claim.save()


def get_claim(claim_id: str) -> ClaimState | None:
    if claim_id in claims:
        return claims[claim_id]
    f = STORE_DIR / f"{claim_id}.json"
    if f.exists():
        cs = ClaimState.from_dict(json.loads(f.read_text()))
        claims[claim_id] = cs
        return cs
    return None


def load_all_persisted() -> None:
    for f in STORE_DIR.glob("CLM-*.json"):
        d = json.loads(f.read_text())
        if d["claim_id"] not in claims:
            claims[d["claim_id"]] = ClaimState.from_dict(d)
        n = int(d["claim_id"].rsplit("-", 1)[1])
        with _lock:
            _claim_counter["n"] = max(_claim_counter["n"], n)
