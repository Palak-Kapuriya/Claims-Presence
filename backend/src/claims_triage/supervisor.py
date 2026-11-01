"""Supervisor owns graph topology and state transitions, not specialist analysis."""
from typing import TypedDict
from langgraph.graph import END, START, StateGraph
from claims_triage.agents.specialists import (
    document_agent, history_agent, policy_agent, risk_agent, triage_agent,
)
from claims_triage.schemas import AgentResult, Claim, TriageResponse


class SupervisorState(TypedDict):
    claim: Claim
    results: list[AgentResult]


def specialist_node(specialist):
    def run(state: SupervisorState) -> dict:
        result = specialist(state["claim"])
        return {"results": [*state["results"], result]}
    return run


def build_graph():
    builder = StateGraph(SupervisorState)
    specialists = [
        ("document", document_agent), ("policy", policy_agent),
        ("history", history_agent), ("risk", risk_agent), ("triage", triage_agent),
    ]
    previous = START
    for name, specialist in specialists:
        builder.add_node(name, specialist_node(specialist))
        builder.add_edge(previous, name)
        previous = name
    builder.add_edge(previous, END)
    return builder.compile()


graph = build_graph()


def triage(claim: Claim) -> TriageResponse:
    final = graph.invoke({"claim": claim, "results": []})
    return TriageResponse(claim_id=claim.claim_id, agent_results=final["results"])
