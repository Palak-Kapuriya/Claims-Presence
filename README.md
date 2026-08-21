# Claims Presence — Agentic FNOL Discovery Prototype

Discovery-stage prototype of an insurance claims pipeline built from narrow,
single-purpose AI agents with real human-in-the-loop handoff points and
calculated (never self-reported) confidence scoring. See `CLAUDE.md` for the
full design brief.

## Run it

```bash
# 1. backend  (needs backend/.env with OPENAI_API_KEY — copy .env.example)
cd backend
venv\Scripts\python -m uvicorn app.main:app --port 8000

# 2. frontend
cd frontend
npm run dev            # http://localhost:5173
```

First-time setup (already done if you received this folder built):

```bash
cd backend
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python scripts\fetch_data.py      # downloads both public datasets
venv\Scripts\python scripts\build_unified.py   # -> data/historical_claims.csv
cd ..\frontend && npm install
```

Tests (no API key needed): `venv\Scripts\python -m pytest tests`

## The pipeline

Intake (conversational, stateful) → Case History → Risk Assessment →
Settlement Estimator → Orchestrator (router) → one of:

- `auto_proceed` / `request_info` → Communication Agent → customer message
- `route_to_investigation` → Investigator Liaison briefs a **human
  investigator** (real form in the Human Queue tab) → findings structured →
  risk assessment **re-runs** → routed again
- `escalate` → Adjuster Liaison briefs a **human adjuster** (real form) →
  their decision → Communication Agent

The pipeline genuinely pauses at human handoffs (claim state persists to
`backend/claim_store/`) and resumes when the form is submitted.

### Guardrails (code, not prompts)

The Orchestrator's model proposal is overridden in code: high fraud
likelihood, value ≥ $50k, 3+ unresolved red flags, or calculated confidence
< 65% can never auto-proceed. The Communication Agent's function signature
cannot receive risk scores or fraud flags — internal scoring cannot leak to
customers by construction.

## Confidence scoring

Calculated in `backend/app/confidence.py` from four visible factors
(weights in parentheses), each shown with its evidence in the UI:

| Factor | Basis |
|---|---|
| Data completeness (.30) | filled + non-vague FNOL/history fields |
| Historical agreement (.35) | share of K similar real cases with aligned outcomes, Laplace-smoothed, small-sample penalty |
| Internal consistency (.20) | named cross-checks (estimate vs claimant value, severity vs range, history flags vs fraud score) |
| Red-flag density (.15) | mechanical deduction per unresolved flag |

## Data (real public datasets)

`scripts/fetch_data.py` downloads:

1. **Kaggle auto-insurance fraud dataset** (GitHub mirror) — 1,000 motor
   claims with real `fraud_reported` labels.
2. **FEMA NFIP redacted flood claims** (OpenFEMA API) — ~8,400 real
   flood/storm property claims (2015+) with real payout amounts.

Unified into `data/historical_claims.csv` (~9,400 rows). Honest mapping
caveats:

- The auto dataset has no settlement-outcome column; `fraud_reported=Y` is
  used as an adverse-outcome proxy, `N` as paid.
- NFIP has no fraud labels → `fraud_flag=unknown`; fraud-related historical
  agreement therefore draws only on the labeled auto rows.
- Peril buckets are coarse: storm/flood/hail (and bushfire, as the nearest
  property-peril proxy) match against NFIP weather claims; motor matches auto.

Claimant identities in test scenarios are synthetic — no real PII.

## UI tabs

- **Live Claim** — intake chat (or scenario quick-fill), live React Flow
  diagram lighting up per agent with decisions + calculated confidence %,
  click any node for full reasoning + confidence breakdown.
- **Human Queue** — real investigator / adjuster forms; submitting resumes
  the paused pipeline live.
- **Batch Simulation** — runs all 13 scenarios through the pipeline and
  charts the routing-decision distribution and confidence histogram
  (mirrors pre-deployment simulation on enterprise agent platforms).

## Known scope cuts

- No DB (JSON snapshots), no auth, in-memory intake sessions.
- Batch runs sequentially (predictable cost/rate-limit behaviour).
- `OPENAI_MODEL` defaults to `gpt-4o-mini`; change in `.env`.
