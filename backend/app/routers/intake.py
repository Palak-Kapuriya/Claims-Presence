from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import BaseModel

from .. import state
from ..agents import intake as intake_agent
from ..state import ClaimState, IntakeSession

router = APIRouter(prefix="/api/intake", tags=["intake"])


class MessageIn(BaseModel):
    message: str


@router.post("/{session_id}/message")
async def send_message(session_id: str, body: MessageIn):
    session = state.sessions.setdefault(session_id, IntakeSession(session_id))
    if session.complete:
        raise HTTPException(400, "intake already complete for this session")
    turn = await run_in_threadpool(intake_agent.run_turn, session, body.message)

    claim_id = None
    if session.complete:
        claim_id = state.new_claim_id()
        session.claim_id = claim_id
        claim = ClaimState(claim_id, session.fnol)
        state.register(claim)
        claim.emit("intake_completed", agent="intake",
                   payload={"fnol": session.fnol.model_dump(),
                            "reasoning": turn.agent_reasoning})
    return {
        "fnol": session.fnol.model_dump(),
        "missing_fields": session.fnol.missing_fields(),
        "vague_fields": session.fnol.vague_fields,
        "next_question": turn.next_question,
        "complete": session.complete,
        "claim_id": claim_id,
        "agent_reasoning": turn.agent_reasoning,
    }
