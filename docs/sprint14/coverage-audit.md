# Sprint 14 baseline and coverage audit

Base: `4b9362c2375d610ef206476f4d1e4333f53d55d4`, verified locally and on
`origin/build/australian-claims-ai`. Work uses a separate Sprint 14 branch.
Tracked files were clean; the existing untracked `backend/venv/` and ignored
bytecode, test caches, frontend build/dependencies are local prerequisites, never
commit inputs. No local `.cache/rag` PDS, embeddings, indexes or model cache exists.
No API key is required for the deterministic workflow.

## Existing evidence

| Area | Existing cases | Scope |
|---|---:|---|
| Unified | 69 | 4 full integrations, 65 component integrations |
| Policy | 34 | Synthetic claims; selected real local PDS prerequisites |
| History/risk | 26 | Deterministic synthetic history/risk components |
| Triage/review | 27 | Deterministic synthesis and workflow components |
| Model runtime | See `evaluations/model_runtime/runner.py:CASES` | Mock-only routing/accounting scenarios |
| Security | See `evaluations/security_auth/matrix.py:CASES` | Real authorization with seeded fixture briefs |
| Retrieval quality | Original21 and heldout16 plus edition-specific query sets | Independent source-anchor diagnostics |

Counts overlap semantically; summing them is not independent coverage. Historical
unified results record 69 passes, but are a prior machine's results, not this
machine's baseline. The starting checkout's full backend suite previously ran
605 passed / 25 skipped; skips require local registered PDS/model artifacts.
Frontend session tests previously ran 3 passes; compilation/build passed.

Existing graph tests cover joins, retries and per-agent failures; MCP tests cover
real local stdio discovery and failures; deployment tests cover admission,
readiness, crash and backup. They do not by themselves prove composed failures,
authenticated intake-to-review isolation, real-world policy correctness or model
prompt-injection resistance. Routine unified cases mostly vary insurer rather
than claim evidence. New scenarios must vary mechanisms, not just identifiers.

## Prerequisites and limits

| Prerequisite | Current state | Consequence |
|---|---|---|
| Python 3.12 / Node 24 | available | offline graph/API/frontend checks feasible |
| Pinned runtime dependencies | local temporary directory + test virtualenv | MCP subprocess import path configured locally |
| Selected PDS/index/embedding/MiniLM files | absent | genuine-PDS retrieval/full integration skipped explicitly |
| Synthetic policy/index/vector fixtures | reproducible locally | mocked policy integrations, never real PDS evidence |
| MCP SDK / local stdio | available | actual local protocol boundary testable offline |
| Paid credentials | neither needed nor configured | provider construction/network blocked; mocks only |

Keep baseline retrieval strategy unchanged. Preserve all historical evaluation
files, Allianz artifacts, labels and frozen splits. Sprint 12 original21 paired
anchors regressed 12 to 11; heldout16 regressed 10 to 7. Sprint 5's related-anchor
limitation remains 12/21. Two labelled citation spans do not supply per-finding
entailment ground truth. Existing unified comparison includes a reference-label
hash mismatch; its zero quality delta is not a comparable quality result.

## Additions

Create a separately versioned dataset with at least ten meaningful cases in each
of routine, missing/conflicting, policy/retrieval, adversarial/authorization.
Freeze split membership and labels before executing. Run actual extraction,
LangGraph, local MCP and human-review synthesis with explicitly synthetic policy
sources where needed; keep a separate real-PDS cohort, blocked when prerequisites
are absent. Distinguish mocked integrations, component evaluations, existing
reused scenarios and new combinations. Add combined reliability faults and
authenticated intake/review regressions. Use independent expectation labels,
not observed-output labels. Report null for unmeasured metrics, errors and skips
as explicit records, per-split denominators and immutable historical comparison.

## Delegation record

| Agent | Requested model | Reasoning | Role |
|---|---|---|---|
| A | `gpt-6-luna` | medium | evaluation architecture, initially read-only |
| B | `gpt-6.1-sol` | high | reliability, initially read-only |
| C | `gpt-6-astra` | high | security/policy, initially read-only |
| D | `gpt-6-luna` | high | metrics, initially read-only |
| E | `gpt-6-astra` | high | final independent audit, read-only; scheduled after implementation |

A–D requests succeeded. All explicit selections use `fork_turns="none"`.
The tools expose task names/statuses, not actual resolved models/reasoning;
requested identities are **not independently verified**. Parent model/reasoning
cannot be changed or confirmed through these delegation tools; the requested
parent assignment is recorded as `gpt-6.1-sol`, high, not asserted as verified.
Only the parent commits/pushes. Write ownership is exclusive: parent owns dataset,
runner and its tests; B owns new reliability tests/report; C owns new security
tests/report and only reproduced MCP-boundary fixes; D owns metrics design doc.
Tests that share state are serialized. E must not edit implementation.
