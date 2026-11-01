# Sprint 1 validation evidence

Validated 1 November 2026 using Python 3.12.14, Node 24.19.0, npm 11.9.0.
Fresh dependencies: FastAPI 0.162.0, Pydantic 2.14.2, LangGraph 1.2.19,
React 19.x, TypeScript 5.9.x and Vite 7.3.7. Exact resolutions are recorded
in backend/requirements.lock and frontend/package-lock.json.

| Check | Outcome |
| --- | --- |
| pytest tests -v | 19 passed, 0 failed, 0 skipped (0.33s) |
| pip check | No broken requirements |
| npm run build | TypeScript check and Vite production build passed; 28 modules |
| GET /health on live Uvicorn | HTTP 200, status ok |
| POST synthetic fixture on live Uvicorn | HTTP 200, five agent results, decision not_made |
| GET frontend on live Vite | HTTP 200, intake entry module present |
| git diff --check | Passed |

The suite covers health; seven invalid input variants; missing fields;
deterministic graph execution and specialist order; explicit unavailable policy
and history; six combinations of document presence and claim amount with human
routing; rejection of approved/rejected response values; frontend CORS preflight.
No API key, real claims, paid API or model request was used.

The initial sandboxed pytest run stalled at its first TestClient request.
Running the same suite outside command sandbox restrictions completed all 19 tests.
Temporary live servers were stopped after smoke checks.

Frontend validation includes compilation, serving, and backend/CORS checks;
a browser-driven form submission test was not run. There are no configured
separate lint, browser, or deployment checks. The Python resolution file pins
installed versions but is not a hash-verified cross-platform lock format.
Auth, persistence, durable human assignment, real parsing/retrieval, operational
hardening and LLM evaluations are outside Sprint 1 and remain unimplemented.
