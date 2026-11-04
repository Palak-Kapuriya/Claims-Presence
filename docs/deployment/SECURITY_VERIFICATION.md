# Hosted-preview security and verification record

Prepared5 November2026 Australia/Sydney. Base Sprint16 `547a405`; existing planning
commit `1536a9c` was retained. This is implementation and local test evidence, not
Google Cloud/Vercel deployment certification. All application model calls/spend:0/US$0.

## Independent review and corrections

A separate reviewer inspected Firebase verification, identity-to-role mapping,
Firestore transaction boundaries, local/hosted isolation, CORS/Host, frontend races,
accounting import and public cost exposure. Findings corrected before finalization:

1. **Stale IdP token acquisition after logout/account switch:** the existing
   DemoSession generation guard began too late. New HostedSessionBridge invalidates
   work before token acquisition, on logout, callback switch and cleanup. Both success
   and outer failure/signOut handlers check the same generation. Delayed-token and
   stale-failure unit regressions cover this boundary.
2. **Anonymous Firestore amplification:** originally denial audit wrote remotely
   before a valid identity existed. Missing/invalid/unregistered identities now do no
   Firestore I/O. A bounded server UID allowlist precedes registry reads; anonymous
   denial metadata is bounded local only. Test forbids every remote call and requires401.
3. **Audit partial commit:** mutation and audit were separate transactions. Intake
   completion, review, assignment and activation now commit their event in the same
   transaction. A forced append failure returns503 with unchanged identity state.
4. **Unused dependency advisory:** the broad Firebase package included unused
   Firestore/gRPC modules with current advisories. Only official App/Auth modules are
   installed; the subsequent npm audit reports zero vulnerabilities. No blanket
   dependency audit suppression or signature/TLS bypass was used.
5. **UID contract mismatch:** Firebase supports128-character UIDs; admin/review
   contracts inherited a100 limit. They now support128 consistently with a signed
   long-UID management/triage/review regression.

## Boundaries exercised

- Real RS256 signatures, fixed trusted Google key-set source, strict Firebase issuer,
  audience, expiry/iat/auth_time, unknown/forged/signature/algorithm failures.
- JWT-provided roles/assignments ignored; server registry+active status+claim scope;
  admin does not gain claim access; durable activation/assignment survives repository
  reconstruction. Forwarded headers do not turn external peers into local identities.
- Malicious/mismatched origins and hosts fail before storage; preflight allows only
  exact new frontend and required headers; HTTPS API/frontend allowlists and no
  redirect on bearer fetches. No HS256/local token issuer in hosted profile.
- Durable review version conflict returns409, mutation auditing is atomic, duplicate
  intake excludes concurrent work, file/body/page bounds remain and all five agents
  execute with mandatory human review/no-decision. Prompt-injection fixture is actual
  untrusted uploaded text, not a source-quality benchmark.
- Source-isolated Policy/MCP verification is retained; missing registered artifacts
  abstain. No provider route can dispatch from hosted-preview, even with a key.
- Transactions reuse the original accounting semantics, preserve uncertain liabilities,
  refuse corrupt/missing state and startup, and require explicit approved create-only
  migration. Export refuses overwrite and leaves source bytes unchanged.
- Cloud Run image binds0.0.0.0 to an injected nondefault PORT in tests; no proxy-header
  trust; nonroot/read-only container; startup and public health separated from policy
  readiness; graceful SIGTERM and actual container recreation tested.

## Exact verification scope

See `evidence/verification.json` and browser/container JSON for final command outcomes.
Backend tests use actual cryptography plus mocked identity key transport/Firestore.
The real container/Chromium runner mocks those external services and HTTPS transport
only; production application/parser/LangGraph/stdio MCP execute. The test-only module
is mounted outside the image and no production setting loads it. A clean production
image with no ADC/approved state explicitly refuses startup. No tests are described
as actual Firebase/Firestore/Cloud Run/Vercel deployment success.

Controlled-local tests and its actual browser/Compose smoke are separately rerun;
local HS256/loopback restrictions, named volumes and historical evaluations remain.
The new shared entrypoint defaults to local127.0.0.1 behavior unless hosted is
explicitly selected. Original production and existing Vercel variables were untouched.

## Remaining risks and blockers

- Cloud provisioning, Firebase accounts/configuration, Firestore rules/IAM/ADC and
  actual HTTPS origins have not been applied or verified. Owner approval is required.
- The authoritative existing accounting source still needs continuity investigation,
  approved snapshot and create-only migration. No fresh allowance fallback exists.
- Direct Firebase browser access requires an explicitly approved Cloud Run edge
  invoker change after private IAM testing, or a separately implemented BFF/IAP.
- A single bounded transactional document is appropriate only for three synthetic
  preview claims. State/audit capacity and per-process rate limits are explicit;
  invited users or restarts can still incur cloud charges. Budgets are not hard caps.
- Latest200 verified audit events are durable; older events are bounded out, anonymous
  denials and telemetry are process-local. This is not a compliance/tamper-proof log.
- Firebase upstream revocation is not checked online per request; app registry
  deactivation prevents further access. Public signup controls and API restrictions
  need operator verification; an unregistered signed account still has no app access.
- Provider/Firestore outages and unknown signing keys fail closed. Cached Google key
  rotation can cause temporary denied logins until cache expiry; no fallback issuer.
- Genuine Chubb/PDS/index/pinned model artifacts remain absent;25 prerequisite skips
  are not policy quality passes. No fabricated citations or accuracy metrics.
- Advisory/secret scans are point-in-time and heuristic. This is a secured synthetic
  preview candidate, not a production security guarantee or free-hosting promise.

## Final executed results

| Check | Actual final result |
|---|---|
| Full backend `pytest tests -q -ra` |728 passed,25 skipped,0 failed;42.60s |
| New hosted coverage |29 cases included in the full run |
| Frontend named tests |11 passed,0 failed/skipped |
| TypeScript / production build |passed |
| Docker build |passed; nonroot10001:10001; image `sha256:389bb6cd7b7f5ecf0b95c3ed8c5b2067c218b25402ef78c1bcd78f1abd8ac16f` |
| Hosted real Chromium/image |3 scenarios passed; external Firebase/Firestore/HTTPS mocked; real graph/MCP; PORT18000; state survives actual container recreation |
| Clean production startup without ADC/migration |refused as required |
| Controlled-local real Chromium / Compose smoke |both passed; original local restrictions and accounting persistence retained |
| Dependency consistency |86 dev/77 runtime pins, pip check and npm lock integrity passed |
| Current PyPI/npm advisory queries |no vulnerabilities reported after narrowing Firebase dependency |
| Heuristic secret scan |182 text files plus README/AGENTS checked;0 findings; binary invoice skipped,private operator state excluded |

All validation containers were stopped gracefully and named accounting/test volumes
retained. Historical Sprint15/Sprint16 evaluations/reports were not rewritten.
No actual cloud or Vercel deployment test ran. Initial new-test failures were
resolved and final results above are new, actually executed outcomes.

Independent final review found no remaining material issue after the logout race,
anonymous storage cost exposure and atomic audit fixes. This scoped finding does
not remove the external deployment and accounting approval gates described above.
