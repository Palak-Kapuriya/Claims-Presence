# Sprint 15 failures and resolutions

| Severity / finding | Resolution and evidence |
| --- | --- |
| High: operator diagnostics could follow redirects/use proxy with local JWT | Fixed-loopback `local_response`, no proxy and no redirects; regression denies forwarding. External acquisition retains required proxy/TLS |
| High: disappearing/replaced budget volume could silently create fresh allowance | Launcher records volume creation and SQLite identity, validates continuity before start/restart/promotion; refuses absent/replaced established accounting; never resets |
| Medium: delayed responses and retained form fields could cross sessions | Controlled state, abort/epoch guards and identity-keyed review state; native expiry/logout clears metadata/evidence/results. Actual delayed upstream response test proves stale result ignored |
| Medium: browser native timer receiver caused partial login | Preserve global timer receiver, register before exposing identity, external-store snapshot notifications; browser catalog request and genuine clock expiry passed; receiver/failure regressions |
| Medium: accepting arbitrary readiness 503 could mask tool/accounting outage | Degraded startup requires live200, ready503 plus protected positive budget/MCP and absent corpus/model checks |
| Medium: no safe degraded-to-verified transition | Explicit `promote` preflights verified artifacts before atomic mode-only update, preserving signing identity, marker and accounting; refusal tested live, success unit-tested only |
| Medium: citation smoke used wrong local corpus root | Verifier binds actual staged operator corpus root; explicit positive fixture regression. Real-source execution still blocked |
| Low: API scenario omitted incident type supplied by UI | Shared `baggage_delay` input added and asserted |
| Low: old shutdown log could falsely attest current graceful shutdown | Require fresh increased shutdown evidence before down; two regressions and actual successful shutdown |
| Test harness: canary placeholder replacement collided with EXTRACTION identifier | Unique placeholders, compilation regression; real API/browser accounting restart passed |
| Test harness: missing scenario incorrectly assumed zero documents | Align assertions with shared claim-form-only fixture; require invoice and itinerary gap flags |
| Test harness: nested delayed-response browser handler could reenter actions | Delay genuine upstream PATCH across session switch using separate controlled delivery; real unchanged reply delivered then ignored |
| External prerequisite: official PDFs/pinned model blocked at proxy | Report missing artifacts and exact diagnostic boundary; no workaround, synthetic substitution or genuine-quality claim |
| Delegation: integration agent usage quota | Preserve delivered code; parent completed corrections and all runtime validation, no silent model substitution |

No unresolved critical/high implementation defect was identified in completed
reviews. External artifacts and production limitations remain readiness blockers.
See [audit](audit.md) and [final evidence](final-report.md).
