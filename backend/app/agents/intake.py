"""Intake Agent - conversational, stateful. Fills the FNOL record turn by turn."""
from typing import Optional

from pydantic import BaseModel, Field

from ..llm import call_structured
from ..schemas import FNOL, PerilType
from ..state import IntakeSession

SYSTEM = """You are the Intake Agent for an insurance claims system. You talk to a
claimant who just experienced a loss. Your only job is to fill a First Notice of
Loss (FNOL) record through natural conversation.

Rules:
- Be empathetic but efficient. Ask ONE question at a time, targeting the most
  important missing or vague field.
- Extract every field you can from what the claimant already said.
- If an answer is vague (e.g. "a few weeks ago", "somewhere near the coast"),
  record your best interpretation AND list that field in vague_fields.
- estimated_value must be a number in dollars (parse "about 10k" -> 10000).
- peril_type must be one of: storm, flood, bushfire, hail, motor, other.
- Set is_complete=true only when all required fields are filled, or the claimant
  clearly wants to stop. Required: policy_number, peril_type, incident_date,
  location, damage_description, estimated_value.
- Never invent facts the claimant did not state."""


class IntakeTurn(BaseModel):
    policy_number: Optional[str] = None
    peril_type: Optional[PerilType] = None
    incident_date: Optional[str] = None
    location: Optional[str] = None
    damage_description: Optional[str] = None
    estimated_value: Optional[float] = None
    claimant_name: Optional[str] = None
    vague_fields: list[str] = Field(default_factory=list)
    next_question: Optional[str] = None
    is_complete: bool = False
    agent_reasoning: str


def run_turn(session: IntakeSession, user_message: str) -> IntakeTurn:
    session.messages.append({"role": "user", "content": user_message})
    transcript = "\n".join(f"{m['role']}: {m['content']}" for m in session.messages)
    user = (f"Current FNOL record so far:\n{session.fnol.model_dump_json()}\n\n"
            f"Conversation so far:\n{transcript}\n\n"
            "Update the FNOL fields from the full conversation, list vague fields, "
            "and either ask the single next question or mark intake complete.")
    turn = call_structured(SYSTEM, user, IntakeTurn)

    for field in FNOL.model_fields:
        if field == "vague_fields":
            continue
        new = getattr(turn, field, None)
        if new not in (None, ""):
            setattr(session.fnol, field, new)
    session.fnol.vague_fields = turn.vague_fields
    if turn.next_question:
        session.messages.append({"role": "assistant", "content": turn.next_question})
    session.complete = turn.is_complete and session.fnol.is_complete()
    return turn
