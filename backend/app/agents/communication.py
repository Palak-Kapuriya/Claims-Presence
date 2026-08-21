"""Communication Agent - drafts the customer-facing message.

CONTEXT FIREWALL: this function's signature is the enforcement mechanism - it
can only ever see the final decision and its high-level reason. Risk scores,
fraud flags and internal reasoning are not passed in, so they cannot leak."""
from typing import Optional

from pydantic import BaseModel

from ..llm import call_structured
from ..schemas import CustomerMessage

SYSTEM = """You are the Communication Agent for an insurance company. Draft a
clear, warm, professional message to the claimant about their claim outcome.
Rules:
- Only state what is in the final decision you are given. Never speculate about
  internal assessments, risk scoring, or fraud checks.
- Never promise anything not explicitly approved.
- If the decision asks the claimant for more information, list exactly what is
  needed and how to respond.
- If a settlement amount or range is provided, state it plainly with any caveats
  given. Keep it under 200 words, plain language."""


class MessageOut(CustomerMessage):
    agent_reasoning: str


def run(claim_number: str, claimant_name: Optional[str], final_decision: str,
        high_level_reason: str,
        settlement_range: Optional[tuple[float, float]] = None,
        final_amount: Optional[float] = None,
        info_needed: Optional[list[str]] = None) -> tuple[CustomerMessage, str]:
    parts = [
        f"Claim number: {claim_number}",
        f"Claimant name: {claimant_name or 'the claimant'}",
        f"Final decision: {final_decision}",
        f"High-level reason (customer-safe): {high_level_reason}",
    ]
    if final_amount is not None:
        parts.append(f"Approved amount: ${final_amount:,.0f}")
    elif settlement_range:
        parts.append(f"Preliminary settlement range: ${settlement_range[0]:,.0f}"
                     f"-${settlement_range[1]:,.0f} (subject to final review)")
    if info_needed:
        parts.append(f"Information needed from claimant: {info_needed}")
    out = call_structured(SYSTEM, "\n".join(parts), MessageOut)
    return CustomerMessage(subject=out.subject, body=out.body), out.agent_reasoning
