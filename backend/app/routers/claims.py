import asyncio
import json
import threading
from pathlib import Path

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from .. import pipeline, state
from ..schemas import FNOL
from ..state import ClaimState

router = APIRouter(prefix="/api", tags=["claims"])

SCENARIOS_PATH = Path(__file__).resolve().parents[3] / "scenarios" / "scenarios.json"


@router.get("/scenarios")
def scenarios():
    return json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))


@router.post("/claims/from_fnol")
def create_from_fnol(fnol: FNOL):
    if not fnol.is_complete():
        raise HTTPException(400, f"FNOL incomplete: missing {fnol.missing_fields()}")
    claim_id = state.new_claim_id()
    claim = ClaimState(claim_id, fnol)
    state.register(claim)
    claim.emit("intake_completed", agent="intake",
               payload={"fnol": fnol.model_dump(),
                        "reasoning": "FNOL supplied directly (quick-fill scenario)."})
    return {"claim_id": claim_id}


@router.post("/claims/{claim_id}/run")
def run_claim(claim_id: str):
    claim = state.get_claim(claim_id)
    if not claim:
        raise HTTPException(404, "unknown claim")
    if claim.status not in ("created",):
        raise HTTPException(400, f"claim is {claim.status}, cannot start")
    threading.Thread(target=pipeline.run_pipeline, args=(claim,), daemon=True).start()
    return {"status": "started"}


@router.get("/claims")
def list_claims():
    state.load_all_persisted()
    return [{"claim_id": c.claim_id, "status": c.status,
             "peril_type": c.fnol.peril_type,
             "estimated_value": c.fnol.estimated_value}
            for c in state.claims.values()]


@router.get("/claims/{claim_id}")
def get_claim(claim_id: str):
    claim = state.get_claim(claim_id)
    if not claim:
        raise HTTPException(404, "unknown claim")
    return claim.to_dict()


@router.get("/claims/{claim_id}/events")
async def claim_events(claim_id: str, after: int = -1):
    claim = state.get_claim(claim_id)
    if not claim:
        raise HTTPException(404, "unknown claim")

    async def gen():
        idx = after + 1
        idle = 0.0
        while True:
            events = claim.events
            while idx < len(events):
                ev = events[idx]
                idx += 1
                idle = 0.0
                yield {"event": ev["type"], "data": json.dumps(ev)}
            if claim.status in ("completed", "failed") and idx >= len(claim.events):
                yield {"event": "stream_end", "data": json.dumps({"status": claim.status})}
                return
            await asyncio.sleep(0.3)
            idle += 0.3
            if idle > 1800:
                return

    return EventSourceResponse(gen())
