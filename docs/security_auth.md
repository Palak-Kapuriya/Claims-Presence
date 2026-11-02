# Sprint 9: local demonstration authentication and authorization

This simulates a trusted identity provider for synthetic Australian travel claims. It is not a production login, OAuth authorization server or OpenID Connect provider. No passwords, refresh tokens, paid inference or external provider integration are introduced. Stop after Sprint 9.

## Concepts and trust boundaries

Authentication identifies the caller; authorization determines whether that caller can perform an action on this claim. OAuth 2.0 delegates access; OpenID Connect adds identity assertions. A JWT carries signed claims: it is not encryption and does not grant universal access. Short-lived access tokens accompany API calls; refresh tokens would renew sessions and are deliberately absent here.

RBAC grants role capabilities. Attribute checks narrow them by explicit assignment or team. Object-level authorization prevents IDOR when someone changes a claim ID in a URL or intake body. Least privilege and default-deny reject unknown identities, claims, actions and scopes. JWT issuer identifies the trusted source, audience identifies this API, and expiration bounds the session. Audit logging records action outcomes; application logging diagnoses execution. Hiding a React button is only presentation: every API call independently enforces authorization.

The local operator and signing configuration form the issuer trust boundary. Browser requests, forwarded headers, uploaded documents and JWT contents before verification are untrusted. FastAPI validates a token then resolves identity, permissions and scope from its own registry. The graph and MCP tools receive no authority from document text. The bounded DemoStore separates mutable review progress from immutable source briefs.

## Local setup and signed tokens

Defaults deny all protected API access. In a shell used by the local backend and CLI, explicitly enable:

```sh
export CLAIMS_ENV=local
export CLAIMS_DEMO_AUTH=true
export CLAIMS_LOCAL_REVIEW_DEMO=true
export CLAIMS_DEMO_TOKEN_CLI=true
export CLAIMS_DEMO_JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
.venv/bin/python -m claims_triage.security demo-reviewer-a
```

Keep signing material in the shell, never tracked files. Use the same secret in the backend process. Bind uvicorn to `127.0.0.1`, never a public interface. Issue a token in a private terminal and paste it into the local UI; do not put it in shell arguments, URLs, logs or screenshots. Restart the frontend with `VITE_LOCAL_AUTH_DEMO=true` to display the password-style token field on localhost. The UI sends bearer headers, stores tokens only in memory and clears identity, claim results and documents on expiry/logout. Tokens last at most 900 seconds; issue another locally when expired. Refresh tokens and browser persistent token storage are absent.

Issuance is an operator-only CLI with fixed subject choices, explicit local/auth/CLI gates and active registry lookup. No HTTP token endpoint exists; users cannot request administrator tokens from the application. Possession of the local signing environment is a trusted operator capability, including issuing `demo-admin`. CLI flag does not enable HTTP issuance. Leave it false in a backend-only environment when issuance is not needed.

PyJWT (maintained dependency, HS256 only) verifies signature, required subject/role/issuer/audience/expiration/issued-at/not-before/token-use claims, exact issuer and audience, temporal validity and access-token type. Header type must be JWT. Numeric dates must be integers. Malformed, unsupported/none algorithms, invalid dates, unknown/inactive subjects and inconsistent roles return generic 401 with a Bearer challenge. The secret must have at least 32 bytes and 12 distinct characters; missing/invalid secrets fail closed. Signing material must be randomly generated; length checks are not an entropy guarantee. Unsigned header parsing only checks token type before PyJWT signature validation; no unverified payload authorizes anything. Signed client assignment/team fields are ignored; server registry state is authoritative on every request, including deactivation and assignment changes.

## Permissions and claim model

| Role | Explicit capabilities | Claim scope |
| --- | --- | --- |
| reviewer | Read brief/state; update notes, answers, acknowledgements and permitted review transitions; triage; parse documents | Explicit assigned claim IDs |
| senior_reviewer | Same claim capabilities; inspect review metadata | Explicit server-side team scope |
| administrator | Read bounded audit metadata; manage restricted synthetic assignments and activation | No claim-reading or review/triage/document capability |

| Synthetic subject | Role | Team/scope |
| --- | --- | --- |
| demo-reviewer-a | reviewer | team-a, SYN-001 |
| demo-reviewer-b | reviewer | team-a, SYN-002 |
| demo-reviewer-c | reviewer | team-b, SYN-003 |
| demo-senior-a | senior_reviewer | explicitly team-a: SYN-001, SYN-002 |
| demo-admin | administrator | no claim scope |
| demo-inactive | inactive reviewer | denied despite SYN-001 assignment |

The fixed `CLAIM_TEAMS` registry is a synthetic fixture, not customer isolation infrastructure. Unknown claims are denied, including new intake IDs. Administrators may grant/revoke assignments for existing reviewers only within their registered team and activate/deactivate non-admin synthetic users. They cannot create arbitrary identities, change roles, alter teams, deactivate administrators or grant administrators claim access. These administrative changes are process-local and reset on restart. There is no approval/rejection/payment/fraud/coverage capability.

## Protected routes and workflow

| Endpoint | Check |
| --- | --- |
| POST /api/v1/claims/triage | Authentication, claim:triage, body claim scope before graph execution |
| POST /api/v1/documents?claim_id=…&document_id=… | Authentication, document:parse and claim scope before parsing |
| GET /api/v1/claims/{id}/review-brief | Authentication, brief:read and claim scope |
| GET /api/v1/claims/{id}/review | Authentication, review:read and claim scope |
| PATCH /api/v1/claims/{id}/review | Authentication, review:update, scope, workflow/reference validation |
| GET /api/v1/session | Authenticated server registry identity and permitted claims |
| PATCH /api/v1/demo/assignments | assignments:manage plus restricted target/team validation |
| PATCH /api/v1/demo/identities | identities:manage plus restricted target validation |
| GET /api/v1/demo/audit | audit:read |

Health remains public. Missing/invalid authentication returns 401 when local demo identity configuration permits authentication; disabled identity mode returns 503. Insufficient non-object capabilities return 403. Unknown/unassigned objects share generic 404 without checking existence. Review-demo-disabled requests return 404; local-origin/peer restrictions return 403. Errors use FastAPI's existing `detail` envelope. No public claim listing exists.

All identity-backed endpoints require the actual loopback peer, approved local Origin where supplied and no cross-site fetch marker. Review store additionally requires `CLAIMS_LOCAL_REVIEW_DEMO=true`. Forwarded and X-Forwarded-For headers establish no trust. A reverse proxy terminating into loopback must not expose this service publicly: local origin checks are defense in depth, not remote identity infrastructure.

Progress follows awaiting_review → in_review → needs_more_information/in_review/review_recorded. Terminal review_recorded cannot be changed. Unknown/duplicate question and evidence references fail. PATCH rejects extra fields, including actor and decision. Actor comes from the authenticated server subject. Review changes cannot mutate source briefs. Duplicate intake IDs cannot overwrite stored evidence. Every output preserves `decision="not_made"` and `human_review_required=true`.

## End-to-end example

Local operator issues `demo-reviewer-a` token → UI verifies its session with FastAPI → signed JWT arrives in Authorization header → PyJWT validates signature, issuer, audience, dates and access type → active server identity supplies reviewer role → RBAC permits brief:read → registry assigns SYN-001 → FastAPI returns its HumanReviewBrief → bounded audit records subject, action, claim and allowed outcome. Changing the requested claim to an unassigned object produces a non-disclosing 404 and no state mutation.

## Audit metadata

The last 500 events are retained under a lock: generated event ID, UTC timestamp, authenticated subject when known, fixed action name, known synthetic claim ID where appropriate, allowed/denied outcome, HTTP status, successful review transition and generated correlation ID. Request headers never select correlation IDs. Every protected `/api/v1/` response, including denied attempts and failures, is recorded. The response includes X-Request-ID. Workflow/validation errors are recorded as denied request outcomes even if initial authentication succeeded.

No token, secret, reviewer note, document, narrative, PDS text or untrusted path is retained. Unknown claim strings are omitted, preventing audit-log injection through identifiers. Audit metadata does not represent an insurance decision. Audit reads require administrator capability and are themselves audited. In-memory audit is bounded, mutable by the process, not durable or tamper-proof.

## Lightweight threat model

Assets: claim briefs, uploaded documents, review progress, policy provenance, synthetic assignments, signing secret and audit metadata. Actors: synthetic reviewers/seniors/admins, malicious browser clients, untrusted document authors and the trusted local operator.

| Threat / boundary | Implemented mitigation | Residual / production need |
| --- | --- | --- |
| IDOR and cross-team requests | Central role plus per-object registry scope on every claim endpoint, generic 404 | Durable ownership model and tenancy enforcement |
| JWT forgery, alg confusion and role escalation | PyJWT explicit HS256, issuer/audience/type/date/required claims, role consistency, active registry | External OIDC issuer, asymmetric keys/JWKS rotation, hardened issuer operations |
| Expired/stolen tokens | Short TTL, server expiry, memory-only UI session, logout/expiry cleanup | TLS, CSP/XSS controls, real session revocation and secure client architecture |
| Unauthorized review/intake mutation | Authorization before processing, server actor, immutable briefs, transition/reference checks, duplicate intake rejection | Concurrency/version control and durable transactional storage |
| Audit-log injection / leakage | Fixed fields/actions, known claim IDs, generated correlation, no raw inputs; bounded storage | Restricted immutable centralized audit retention, monitoring and privacy review |
| Proxy/header spoofing | Actual loopback peer, local configuration, origin checks; ignore forwarding headers | Trusted ingress/proxy configuration and robust production deployment |
| In-memory exhaustion/loss | 100-claim DemoStore, 500-event audit, bounded schemas/request sizes | Distributed persistence, rate limits, authentication abuse controls, recovery |
| Uploaded prompt injection | Documents remain untrusted data; deterministic extraction by default, no document-selected tools/commands | Continued adversarial model/document evaluation and sandboxing |
| MCP tool boundary | Existing three read-only stdio tools, input/output validation, fixed invocation | Production tool identity, process isolation and resource controls |
| Cross-insurer policy contamination | Existing explicit insurer/product/plan/edition selection and independent identity/hash/citation checks | Ongoing provenance/data-governance assurance |

This is demonstration security, not a penetration test or certification. Any local process with the signing key or server-code access can impersonate demo users. Browser extension/XSS token theft is not solved. Loopback is not sufficient behind a public reverse proxy. Store, assignments and audit reset on restart and are neither distributed nor durable. Production requires a real identity provider, secret/key management, transport security, durable transactional authorization data, revocation strategy, access review, abuse limits, operational monitoring and independent security assessment.

## Deterministic evaluation and testing

`evaluations/security_auth/matrix.py` defines 48 real-endpoint scenarios: valid reviewer/senior/admin actions, invalid signatures and claim types, inactive identities, wrong roles, ignored assignments, default-closed configuration, local/proxy restrictions, cross-team access, non-disclosure, forbidden actions and intake/document access. Run `.venv/bin/python -m evaluations.security_auth.runner`; `results.json` records expected/actual outcomes, unexpected grants/denials, denied state mutation and invariant preservation. Actual result: 48/48 expected outcomes, zero unexpected grants/denials, zero denied mutations and zero invariant failures. The harness forces deterministic modes and blocks network connections. It is an authorization evaluation, not a penetration test.

The full backend suite preserves MCP, policy citation, History/Risk, triage and no-decision/human-review regressions. Earlier API tests now use narrowly scoped signed synthetic sessions in `tests/conftest.py`; no security dependency is bypassed. Document tests include the newly required claim ID. The actual TypeScript DemoSession is exercised by `npm run test:session` (Node 24 supports type transformation); no browser storage mock substitutes for session code. Production build includes TypeScript checking. See testing.md for final results.

## Completed cross-reviewer authorization exercise

`test_valid_reviewer_cannot_read_another_reviewers_brief` in
`tests/test_security_auth.py` uses the `security_demo` fixture and `issue_token`
to create valid signed access tokens for reviewer A and reviewer B. It snapshots
both claims' immutable briefs and mutable review progress, then calls the actual
FastAPI SYN-002 brief endpoint as reviewer A. The API must return exactly 404 with
`{"detail":"not_found"}` and neither claim may change.

Positive controls then read SYN-001 as reviewer A and SYN-002 as reviewer B. Both
must return 200 with the right claim ID, mandatory human review and no decision.
Snapshots must still match after all reads. These controls establish that denial
comes from object-level scope, rather than invalid JWTs or a broken endpoint.
Audit records may be appended as designed; the test checks claim state, not that
all system state is unchanged.

Authentication answers who is calling; authorization additionally checks whether
that identity may read this specific claim. Both users have the reviewer role, but
only the assigned user may read each brief. Generic 404 avoids confirming whether
an unassigned object exists. No production security logic changed: this regression
protects the existing IDOR boundary. Run
`.venv/bin/python -m pytest tests/test_security_auth.py -q`.

Interview questions:

1. Why must JWT validation check algorithm, signature, issuer, audience, expiration and token type rather than merely decode a role?
2. Why does reviewer RBAC still require a separate claim assignment/team check, and why does administrator not imply claim access here?
3. How would you prevent object existence disclosure and prove that a denied request did not change review state?

Application paid API spending remains US$0; the project hard ceiling remains US$15. No Sprint 10 work is authorized here.
