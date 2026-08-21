"""Batch simulation: run scenario FNOLs through the pipeline, report the
distribution of routing outcomes and their calculated confidence scores."""
import json
import threading
import uuid
from pathlib import Path

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from .. import pipeline, state
from ..schemas import FNOL
from ..state import ClaimState

router = APIRouter(prefix="/api/batch", tags=["batch"])

SCENARIOS_PATH = Path(__file__).resolve().parents[3] / "scenarios" / "scenarios.json"

batches: dict[str, dict] = {}


class BatchIn(BaseModel):
    scenario_ids: list[str] | None = None   # None = all


def _run_batch(batch_id: str, scenario_ids: list[str] | None) -> None:
    batch = batches[batch_id]
    scenarios = json.loads(SCENARIOS_PATH.read_text(encoding="utf-8"))
    if scenario_ids:
        scenarios = [s for s in scenarios if s["id"] in scenario_ids]
    batch["total"] = len(scenarios)
    for sc in scenarios:
        try:
            fnol = FNOL(**sc["fnol"])
            claim_id = state.new_claim_id()
            claim = ClaimState(claim_id, fnol)
            state.register(claim)
            pipeline.run_pipeline(claim)   # synchronous inside the batch thread
            routing = claim.results.get("orchestrator", {})
            batch["results"].append({
                "scenario_id": sc["id"], "label": sc["label"],
                "category": sc["category"], "claim_id": claim_id,
                "status": claim.status,
                "decision": routing.get("decision"),
                "confidence": (routing.get("confidence") or {}).get("percentage"),
                "guardrail_overrides": routing.get("guardrail_overrides", []),
                "error": claim.error,
            })
        except Exception as e:
            batch["results"].append({"scenario_id": sc["id"], "label": sc.get("label"),
                                     "category": sc.get("category"), "error": str(e)})
        batch["done"] = len(batch["results"])
    batch["status"] = "completed"


@router.post("/run")
def run_batch(body: BatchIn):
    batch_id = uuid.uuid4().hex[:8]
    batches[batch_id] = {"status": "running", "total": 0, "done": 0, "results": []}
    threading.Thread(target=_run_batch, args=(batch_id, body.scenario_ids),
                     daemon=True).start()
    return {"batch_id": batch_id}


@router.get("/{batch_id}")
def get_batch(batch_id: str):
    if batch_id not in batches:
        raise HTTPException(404, "unknown batch")
    return batches[batch_id]
