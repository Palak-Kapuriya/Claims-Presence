"""Dependency-aware orchestration; specialists own analysis, never scheduling."""
import asyncio
from claims_triage.model_runtime.telemetry import traced, span
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timezone
from time import perf_counter
from typing import Annotated, TypedDict, TypeVar

from langgraph.graph import END, START, StateGraph
from claims_triage.agents.specialists import (
    document_agent, history_agent, policy_agent, risk_agent, triage_agent,
)
from claims_triage.schemas import AgentName, AgentResult, Claim, ExecutionAttempt, ExecutionStatus, ExecutionTrace, TriageResponse

ORDER = tuple(AgentName)
DEPENDENCIES = {
    AgentName.DOCUMENT: (), AgentName.HISTORY: (),
    AgentName.POLICY: (AgentName.DOCUMENT,),
    AgentName.RISK: (AgentName.DOCUMENT, AgentName.HISTORY),
    AgentName.TRIAGE: (AgentName.DOCUMENT, AgentName.POLICY, AgentName.HISTORY, AgentName.RISK),
}
T = TypeVar('T')


def merge_by_agent(left: dict[str, T], right: dict[str, T]) -> dict[str, T]:
    merged = dict(left)
    for agent_id, value in right.items():
        if agent_id in merged and merged[agent_id] != value:
            raise ValueError(f'Conflicting update for agent {agent_id}')
        merged[agent_id] = value
    return dict(sorted(merged.items()))


class SupervisorState(TypedDict):
    claim: Claim
    results: Annotated[dict[str, AgentResult], merge_by_agent]
    traces: Annotated[dict[str, ExecutionTrace], merge_by_agent]


Specialist = Callable[[Claim, dict[str, AgentResult]], Awaitable[AgentResult]]


@dataclass(frozen=True)
class ExecutionPolicy:
    timeout_seconds: float = 2.0
    max_attempts: int = 2

    def __post_init__(self):
        if not 0 < self.timeout_seconds <= 60 or not 1 <= self.max_attempts <= 3:
            raise ValueError('Timeout must be (0, 60] seconds; attempts must be 1..3')


async def document(claim, upstream):
    return await asyncio.to_thread(document_agent, claim)


async def history(claim, upstream):
    return await asyncio.to_thread(history_agent, claim)


async def policy(claim, upstream):
    return await asyncio.to_thread(policy_agent, claim, upstream[AgentName.DOCUMENT])


async def risk(claim, upstream):
    return risk_agent(claim, upstream[AgentName.DOCUMENT], upstream[AgentName.HISTORY])


async def final_triage(claim, upstream):
    return triage_agent(claim, upstream)


DEFAULT_SPECIALISTS: dict[AgentName, Specialist] = {
    AgentName.DOCUMENT: document, AgentName.POLICY: policy,
    AgentName.HISTORY: history, AgentName.RISK: risk, AgentName.TRIAGE: final_triage,
}
ERROR_STATUSES = {'failed', 'timed_out', 'blocked'}


def safe_result(name: AgentName, status: ExecutionStatus) -> AgentResult:
    return AgentResult(agent=name, status=status,
                       summary='Specialist unavailable; human review required.',
                       flags=['human_review_required', f'{name}_{status}'])


def specialist_node(name: AgentName, specialist: Specialist, policy: ExecutionPolicy):
    @traced('agent', agent=name.value)
    async def run(state: SupervisorState) -> dict:
        started = datetime.now(timezone.utc)
        timer = perf_counter()
        dependencies = DEPENDENCIES[name]
        upstream = {dep: state['results'][dep] for dep in dependencies}
        attempts = []
        if name != AgentName.TRIAGE and any(r.status in ERROR_STATUSES for r in upstream.values()):
            result = safe_result(name, 'blocked')
        else:
            for number in range(1, policy.max_attempts + 1):
                attempt_start = datetime.now(timezone.utc)
                attempt_timer = perf_counter()
                error_code = None
                managed_failure = False
                try:
                    # Copies prevent one specialist mutating shared state or sibling input.
                    result = await asyncio.wait_for(specialist(
                        state['claim'].model_copy(deep=True),
                        {key: value.model_copy(deep=True) for key, value in upstream.items()},
                    ), timeout=policy.timeout_seconds)
                    managed_failure = (isinstance(result, AgentResult) and name == AgentName.POLICY
                                       and result.policy_analysis is not None and result.status == 'failed')
                    if not isinstance(result, AgentResult) or result.agent != name or (result.status not in {'completed', 'not_configured'} and not managed_failure):
                        raise ValueError('Invalid specialist result')
                    if managed_failure: error_code = 'specialist_failure'
                except TimeoutError:
                    result = safe_result(name, 'timed_out')
                    error_code = 'specialist_timeout'
                except Exception:
                    # Exception messages may contain claim text or credentials; never expose them.
                    result = safe_result(name, 'failed')
                    error_code = 'specialist_failure'
                attempts.append(ExecutionAttempt(
                    attempt=number, status=result.status, error_code=error_code,
                    started_at=attempt_start, ended_at=datetime.now(timezone.utc),
                    duration_ms=(perf_counter() - attempt_timer) * 1000,
                ))
                if error_code is None or managed_failure:
                    break
        trace = ExecutionTrace(
            agent=name, status=result.status, dependencies=list(dependencies),
            started_at=started, ended_at=datetime.now(timezone.utc),
            duration_ms=(perf_counter() - timer) * 1000, attempts=attempts,
        )
        return {'results': {name: result}, 'traces': {name: trace}}
    return run


def build_graph(specialists: dict[AgentName, Specialist] | None = None,
                policy: ExecutionPolicy = ExecutionPolicy(),
                node_policies: dict[AgentName, ExecutionPolicy] | None = None):
    runners = {**DEFAULT_SPECIALISTS, **(specialists or {})}
    builder = StateGraph(SupervisorState)
    for name in ORDER:
        builder.add_node(name, specialist_node(name, runners[name], (node_policies or {}).get(name, policy)))
    builder.add_edge(START, AgentName.DOCUMENT)
    builder.add_edge(START, AgentName.HISTORY)
    builder.add_edge(AgentName.DOCUMENT, AgentName.POLICY)
    builder.add_edge([AgentName.DOCUMENT, AgentName.HISTORY], AgentName.RISK)
    builder.add_edge(list(DEPENDENCIES[AgentName.TRIAGE]), AgentName.TRIAGE)
    builder.add_edge(AgentName.TRIAGE, END)
    return builder.compile()


# Ten PDF parses have individual 3-second hard deadlines; do not retry this read-only batch.
graph = build_graph(node_policies={AgentName.DOCUMENT: ExecutionPolicy(40, 1), AgentName.POLICY: ExecutionPolicy(30, 1), AgentName.HISTORY: ExecutionPolicy(10, 1)})


@traced('graph')
async def atriage(claim: Claim, workflow=None) -> TriageResponse:
    final = await (workflow if workflow is not None else graph).ainvoke(
        {'claim': claim, 'results': {}, 'traces': {}})
    with span('review_brief'):
        brief=final['results'][AgentName.TRIAGE].review_brief
    if brief is None:
        from claims_triage.agents.review import synthesize
        brief=synthesize(claim,{name:final['results'][name] for name in DEPENDENCIES[AgentName.TRIAGE]})
        brief.review_priority='attention' if brief.review_priority=='routine' else brief.review_priority
        brief.priority_rule_ids=list(dict.fromkeys([*brief.priority_rule_ids,'TRIAGE-A1-INCOMPLETE']))
        brief.missing_information.append('triage:brief_unavailable')
    brief.agent_statuses[AgentName.TRIAGE]=final['results'][AgentName.TRIAGE].status
    return TriageResponse(
        claim_id=claim.claim_id,
        review_brief=brief,
        agent_results=[final['results'][name] for name in ORDER],
        execution_trace=[final['traces'][name] for name in ORDER],
    )


def triage(claim: Claim, workflow=None) -> TriageResponse:
    """Synchronous entry point for scripts; async callers should await atriage."""
    return asyncio.run(atriage(claim, workflow))
