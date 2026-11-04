# Cost review: low-cost preview, not guaranteed free hosting

Prepared5 November2026 Australia/Sydney. No billing upgrade, API provisioning,
cloud resource, deployment or paid application model call was performed. Current
account eligibility, regional prices and trial status cannot be verified without
authorized cloud access. Check official pages at provisioning time:
[Cloud Run pricing](https://cloud.google.com/run/pricing),
[Firestore pricing](https://cloud.google.com/firestore/pricing),
[Cloud Build](https://cloud.google.com/build/pricing),
[Artifact Registry](https://cloud.google.com/artifact-registry/pricing),
[Firebase Authentication](https://firebase.google.com/pricing),
[Vercel](https://vercel.com/pricing).

| Service | Could incur charges | Scope/control before approval |
|---|---|---|
| Cloud Run Sydney | CPU/RAM/request usage outside free allowance, egress, startup/CPU boost if selected | Request billing,1CPU2GiB,min0,max1,concurrency2; app240s/platform300s; no idle min-instance charge promised |
| Firestore Native | Reads/writes/deletes/storage/backups and outbound transfer; transactions/retries consume operations | One bounded private900KB document, no Cloud SQL; explicit migrated state; verify default-database/free-quota eligibility and Sydney location |
| Firebase Authentication | Provider/MAU/Identity Platform tier, abuse protections; SMS is potentially costly | Operator-provisioned email/password only; no phone/SMS or paid providers; verify plan and signup controls |
| Cloud Build | Build minutes/machine/storage/network, repeated trigger builds | Branch regex exact; builds/pushes only, not automatic deploy; disable unnecessary triggers |
| Artifact Registry | Container image storage/egress/scanning features | Dedicated small repo, owner-approved retention; never confuse image cleanup with ledger deletion |
| Cloud Logging | Ingested/retained logs | No request headers/payload/access logs; review log retention/billing; do not log tokens/passwords |
| Secret Manager | Secret versions/access and optional features | No shared app signing/model secret needed; use managed ADC, not exported keys |
| Vercel | Usage/plan constraints and commercial-use eligibility | New Hobby project only if eligible; no existing project/billing changes; verify current quotas and terms |
| Cross-provider/region network | Google→Vercel/browser egress and Firestore region traffic | Co-locate state in Sydney; bounded uploads/response; no large genuine corpus downloads |

Firebase web configuration is public identification, not a billing cap. The app
has no paid model routes; US$15 model accounting does **not** cap infrastructure
charges. Invalid/missing/unregistered identities do no Firestore I/O. Verified
requests still perform multiple reads and usually an audited transaction; an invited
account can consume quota. A burst60/refill120-per-minute per-process limiter is
not distributed and resets on process recreation. Maximum instances1 and IAM-private
initial access reduce exposure but do not create a hard spending ceiling. Periodic
health refreshes access Firestore while an instance is active. Cloud Run may scale
to zero, delaying that work until traffic returns; do not rely on a permanent process.

Set owner-reviewed budgets/alerts and billing notifications before provisioning;
alerts are **not hard spending limits**. Service quotas and access restriction,
manual service shutdown and trigger disablement are practical controls. Avoid
opening public invocation until auth tests and explicit owner approval. Do not
create Cloud SQL, scheduled always-on workers, minimum instances, GPUs or paid model
endpoints for this preview.

When free-trial credits expire or are exhausted, behavior depends on the account's
billing state and provider terms: services may stop/suspend unless billing is
upgraded, or continue billing on an already paid account. Do not promise free
continuity. Vercel and Firebase limits have their own lifecycles. Preserve approved
Firestore exports/accounting continuity and an orderly shutdown plan; never delete
active accounting merely to reduce usage or regain model allowance. The owner must
approve any billing-plan upgrade or additional potentially billable resource.
