"""Investigator Liaison Agent - briefs a human investigator, then structures
their free-text findings back into the pipeline's schema."""
from pydantic import BaseModel

from ..llm import call_structured
from ..schemas import (CaseHistoryResult, FNOL, InvestigatorBrief,
                       InvestigatorFindings, RiskAssessment, StructuredFindings)

BRIEF_SYSTEM = """You are the Investigator Liaison Agent. A claim needs real-world
verification that no AI can do (site visit, interviews, physical evidence). Write
a structured brief for a HUMAN field investigator: exactly what to verify, the
specific open questions, which red flags need checking, and a priority level.
Be specific and actionable - an investigator should be able to work from this
without reading the whole file."""

DEBRIEF_SYSTEM = """You are the Investigator Liaison Agent debriefing a human field
investigator. Convert their free-text findings into structured form for the Risk
Assessment Agent: verified facts, contradictions found, per-red-flag resolutions
(confirmed / cleared / inconclusive), and a short summary. Preserve their meaning
exactly - do not soften or embellish findings."""


class BriefOut(InvestigatorBrief):
    agent_reasoning: str


class DebriefOut(StructuredFindings):
    agent_reasoning: str


def brief(fnol: FNOL, history: CaseHistoryResult,
          risk: RiskAssessment) -> tuple[InvestigatorBrief, str]:
    user = (f"FNOL:\n{fnol.model_dump_json()}\n\n"
            f"Case history summary:\n{history.summary}\n\n"
            f"Risk assessment: severity={risk.severity.level} "
            f"fraud={risk.fraud_likelihood.level} urgency={risk.urgency.level}\n"
            f"Red flags: {risk.red_flags}")
    out = call_structured(BRIEF_SYSTEM, user, BriefOut)
    return InvestigatorBrief(**out.model_dump(exclude={"agent_reasoning"})), out.agent_reasoning


def debrief(raw: InvestigatorFindings,
            red_flags: list[str]) -> tuple[StructuredFindings, str]:
    user = (f"Red flags that were sent for checking: {red_flags}\n\n"
            f"Investigator's form submission:\n"
            f"Field notes: {raw.field_notes}\n"
            f"Red flag resolutions marked on the form: {raw.red_flag_resolutions}\n"
            f"Evidence notes: {raw.evidence_notes or 'none'}")
    out = call_structured(DEBRIEF_SYSTEM, user, DebriefOut)
    return StructuredFindings(**out.model_dump(exclude={"agent_reasoning"})), out.agent_reasoning
