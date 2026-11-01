import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type ExecutionStatus = 'completed' | 'not_configured' | 'failed' | 'timed_out' | 'blocked';
type Trace = {agent: string; status: ExecutionStatus; started_at: string; ended_at: string; duration_ms: number; dependencies: string[]; attempts: {attempt: number; status: ExecutionStatus; error_code: string | null}[]};
type Result = { claim_id: string; routing: 'human_review_required'; decision: 'not_made'; mode: 'deterministic_stub'; agent_results: {agent: string; status: ExecutionStatus; summary: string; flags: string[]}[]; execution_trace: Trace[] };
const base = (import.meta as ImportMeta & {env: {VITE_API_BASE?: string}}).env.VITE_API_BASE ?? 'http://localhost:8000';

function App() {
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError(''); setResult(null);
    try {
      const response = await fetch(`${base}/api/v1/claims/triage`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({claim_id: form.get('claim_id'), insurance_type: form.get('insurance_type'), state: form.get('state'), incident_description: form.get('incident_description'), claimed_amount_aud: Number(form.get('amount')), documents: []}),
      });
      if (!response.ok) throw new Error(`Request failed (${response.status}). Check the form and backend.`);
      setResult(await response.json() as Result);
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
    finally { setBusy(false); }
  }
  return <main><h1>Australian claims triage</h1><p>Synthetic demonstration only. All claims require human review. No approval or rejection is made.</p>
    <form onSubmit={submit}>
      <label>Synthetic claim ID<input name="claim_id" required maxLength={100} defaultValue="SYN-001" /></label>
      <label>Insurance type<select name="insurance_type"><option value="motor">Motor</option><option value="home">Home</option><option value="contents">Contents</option></select></label>
      <label>State or territory<select name="state">{['ACT','NSW','NT','QLD','SA','TAS','VIC','WA'].map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Incident description<textarea name="incident_description" required minLength={10} maxLength={5000} placeholder="Use invented details only" /></label>
      <label>Claimed amount (AUD)<input name="amount" type="number" min="0.01" max="100000000" step="0.01" required /></label>
      <button disabled={busy}>{busy ? 'Triaging…' : 'Request human triage'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <section aria-live="polite"><h2>Human review required</h2><p>Claim: {result.claim_id} · Decision: {result.decision}</p>{result.agent_results.map(r => <article key={r.agent}><h3>{r.agent} agent</h3><p>{r.summary}</p><p>Status: {r.status}</p><ul>{r.flags.map(flag => <li key={flag}>{flag}</li>)}</ul></article>)}<details><summary>Execution trace</summary>{result.execution_trace.map(t => <article key={t.agent}><h3>{t.agent}: {t.status}</h3><p>Dependencies: {t.dependencies.join(", ") || "none"}</p><p>{t.duration_ms.toFixed(2)} ms · {t.attempts.length} attempts</p><p>Started: {t.started_at}<br />Ended: {t.ended_at}</p></article>)}</details></section>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
