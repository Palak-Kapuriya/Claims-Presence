import threading

from fastapi import APIRouter, HTTPException

from .. import pipeline, state
from ..schemas import AdjusterDecision, InvestigatorFindings

router = APIRouter(prefix="/api/human", tags=["human"])


@router.get("/pending")
def pending():
    state.load_all_persisted()
    out = []
    for c in state.claims.values():
        if c.status == "awaiting_investigator":
            out.append({"claim_id": c.claim_id, "role": "investigator",
                        "fnol": c.fnol.model_dump(),
                        "brief": c.results.get("investigator_brief"),
                        "red_flags": c.results.get("risk_assessment", {}).get("red_flags", [])})
        elif c.status == "awaiting_adjuster":
            out.append({"claim_id": c.claim_id, "role": "adjuster",
                        "fnol": c.fnol.model_dump(),
                        "brief": c.results.get("adjuster_brief"),
                        "estimate": c.results.get("settlement")})
    return out


@router.post("/investigator/{claim_id}")
def submit_investigation(claim_id: str, findings: InvestigatorFindings):
    claim = state.get_claim(claim_id)
    if not claim or claim.status != "awaiting_investigator":
        raise HTTPException(400, "claim is not awaiting an investigator")
    threading.Thread(target=pipeline.resume_with_investigator,
                     args=(claim, findings), daemon=True).start()
    return {"status": "resumed"}


@router.post("/adjuster/{claim_id}")
def submit_adjustment(claim_id: str, decision: AdjusterDecision):
    claim = state.get_claim(claim_id)
    if not claim or claim.status != "awaiting_adjuster":
        raise HTTPException(400, "claim is not awaiting an adjuster")
    threading.Thread(target=pipeline.resume_with_adjuster,
                     args=(claim, decision), daemon=True).start()
    return {"status": "resumed"}
