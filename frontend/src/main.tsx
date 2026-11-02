import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import {ReviewDashboard, type Brief} from './ReviewDashboard';

import {demoSession} from './session';
import {Observability} from './Observability';
import {DemoLogin} from './DemoLogin';
const localDemo=(import.meta as ImportMeta & {env:{VITE_LOCAL_AUTH_DEMO?:string}}).env.VITE_LOCAL_AUTH_DEMO==='true' && ['localhost','127.0.0.1','[::1]'].includes(window.location.hostname);

type ExecutionStatus = 'completed' | 'not_configured' | 'failed' | 'timed_out' | 'blocked';
type Trace = {agent: string; status: ExecutionStatus; started_at: string; ended_at: string; duration_ms: number; dependencies: string[]; attempts: {attempt: number; status: ExecutionStatus; error_code: string | null}[]};
type DocumentInput = {document_id: string; kind: string; description: string; media_type: string; content_base64: string};
type DocumentEvidence = {document_id: string; parse_status: string; extraction_status: string; authenticity: 'not_verified'; flags: string[]; facts: unknown};
type PolicyReport = {status: string; support_status: string; decision: 'not_made'; requires_human_review: true; human_review_reasons: string[]; findings: {category: string; explanation: string; citation: {quote: string; page: number; source_url: string; edition: string}}[]};
type ReviewSignal = {code: string; explanation: string; severity: 'info' | 'review' | 'priority_review'; category: string; references: {origin: string; ref: string}[]; limitations: string[]; verification_step: string};
type HistoryReport = {availability: string; total_matching_records: number | null; incident_type_counts: Record<string,number>; amount_totals_by_currency: Record<string,string>; temporal_summary: Record<string,string | number | null>; data_limitations: string[]; human_review_notes: string[]};
type Result = { review_brief: Brief | null; claim_id: string; routing: 'human_review_required'; decision: 'not_made'; mode: 'deterministic_stub' | 'live_extraction'; agent_results: {agent: string; status: ExecutionStatus; summary: string; flags: string[]; document_evidence: DocumentEvidence[]; policy_analysis: PolicyReport | null; history_analysis: HistoryReport | null; risk_analysis: {signals: ReviewSignal[]} | null}[]; execution_trace: Trace[] };
const base = (import.meta as ImportMeta & {env: {VITE_API_BASE?: string}}).env.VITE_API_BASE ?? 'http://localhost:8000';

function App() {
  const [,setSessionVersion]=useState(0);
  useEffect(()=>demoSession.subscribe(()=>{setSessionVersion(v=>v+1);setResult(null);setDocuments([]);setError(demoSession.identity?'':'Session cleared or expired. Authenticate before accessing claims.');}),[]);
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [documents, setDocuments] = useState<DocumentInput[]>([]);
  const [kind, setKind] = useState('claim_form');
  const [policy, setPolicy] = useState({insurer_id: '', product_id: '', plan_id: '', edition: ''});
  async function upload(files: FileList | null) {
    if (!files) return;
    if (documents.length + files.length > 10) { setError('Maximum 10 documents.'); return; }
    const sessionVersion=demoSession.version;
    setUploading(true); setError(''); setResult(null);
    try {
      const added: DocumentInput[] = [];
      for (const [index, file] of Array.from(files).entries()) {
        if (file.size > 512 * 1024) throw new Error('Each file must be at most 512 KiB.');
        const id = `SYN-DOC-${Date.now()}-${index}`;
        const response = await fetch(`${base}/api/v1/documents?claim_id=${encodeURIComponent((document.querySelector('[name="claim_id"]') as HTMLInputElement).value)}&document_id=${id}&kind=${kind}`, {
          method: 'POST', headers: {...demoSession.headers(), 'Content-Type': file.type || (file.name.endsWith('.txt') ? 'text/plain' : 'application/octet-stream')}, body: file,
        });
        if (!response.ok) throw new Error(`Document could not be parsed: ${JSON.stringify((await response.json()).detail)}`);
        added.push((await response.json()).document as DocumentInput);
      }
      if(sessionVersion===demoSession.version)setDocuments(previous => [...previous, ...added]);
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed'); }
    finally { setUploading(false); }
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const sessionVersion=demoSession.version;
    setBusy(true); setError(''); setResult(null);
    try {
      const response = await fetch(`${base}/api/v1/claims/triage`, {
        method: 'POST', headers: {...demoSession.headers(), 'Content-Type': 'application/json'},
        body: JSON.stringify({claim_id: form.get('claim_id'), insurance_type: 'travel', state: form.get('state'), incident_description: form.get('incident_description'), claimed_amount_aud: Number(form.get('amount')), documents, synthetic_customer_id: form.get('customer_id') || null, incident_date: form.get('incident_date') || null, policy_selection: Object.values(policy).some(Boolean) ? policy : null}),
      });
      if (!response.ok) throw new Error(`Request failed (${response.status}). Check the form and backend.`);
      const data=await response.json() as Result;
      if(sessionVersion===demoSession.version)setResult(data);
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
    finally { setBusy(false); }
  }
  return <main><h1>Australian travel claims triage</h1><p>Synthetic demonstration only. All claims require human review. No approval or rejection is made.</p>
    {localDemo&&<><DemoLogin base={base}/><Observability base={base}/></>}
    <form onSubmit={submit}>
      <label>Synthetic claim ID<input name="claim_id" required maxLength={100} defaultValue="SYN-001" /></label>
      <label>Synthetic customer ID (optional)<input name="customer_id" pattern="SYN-CUST-[0-9]{3}" placeholder="SYN-CUST-001" /></label><label>Declared incident date (optional)<input name="incident_date" type="date" /></label>
      <p>Insurance type: travel · Claim amount: AUD</p>
      <label>State or territory<select name="state">{['ACT','NSW','NT','QLD','SA','TAS','VIC','WA'].map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Incident description<textarea name="incident_description" required minLength={10} maxLength={5000} placeholder="Use invented details only" /></label>
      <label>Claimed amount (AUD)<input name="amount" type="number" min="0.01" max="100000000" step="0.01" required /></label>
      <details><summary>Explicit policy selection</summary><p>Enter registered identifiers. These do not establish the customer's actual contract. Empty selection produces human-review abstention.</p>
        {(Object.keys(policy) as (keyof typeof policy)[]).map(key => <label key={key}>{key}<input value={policy[key]} maxLength={150} onChange={e => setPolicy(previous => ({...previous, [key]: e.target.value}))} /></label>)}
        <button type="button" onClick={() => setPolicy({insurer_id: 'chubb-au', product_id: 'leisure-travel-single-trip', plan_id: 'overseas-comprehensive', edition: 'prepared-2025-10-30-cah-auctis-pds-1025'})}>Use registered Chubb synthetic example</button>
      </details>
      <fieldset disabled={uploading || busy || !demoSession.identity?.permitted_claims.length}><legend>Synthetic documents only</legend>
        <label>Declared type for next upload<select value={kind} onChange={e => setKind(e.target.value)}>{['claim_form','invoice','itinerary','police_report','other'].map(k => <option key={k}>{k}</option>)}</select></label>
        <label>Text or text-based PDF (512 KiB each, maximum 10 pages)<input type="file" accept=".txt,.pdf,text/plain,application/pdf" multiple onChange={e => { void upload(e.target.files); e.target.value = ''; }} /></label>
        {uploading && <p role="status">Parsing synthetic documents…</p>}
        <ul>{documents.map(d => <li key={d.document_id}>{d.document_id} ({d.kind}) <button type="button" onClick={() => { setDocuments(previous => previous.filter(x => x.document_id !== d.document_id)); setResult(null); }}>Remove</button></li>)}</ul>
      </fieldset>
      <button disabled={busy || uploading || !demoSession.identity?.permitted_claims.length}>{busy ? 'Triaging…' : 'Request human triage'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result?.review_brief && <ReviewDashboard brief={result.review_brief} base={base}/>}
    {result && <section aria-live="polite"><h2>Human review required</h2><p>Claim: {result.claim_id} · Decision: {result.decision}</p>{result.agent_results.map(r => <article key={r.agent}><h3>{r.agent} agent</h3><p>{r.summary}</p><p>Status: {r.status}</p><ul>{r.flags.map(flag => <li key={flag}>{flag}</li>)}</ul>{r.document_evidence.map(d => <details key={d.document_id}><summary>{d.document_id}: {d.parse_status} / {d.extraction_status}</summary><p>Authenticity: {d.authenticity}</p><pre style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>{JSON.stringify(d.facts, null, 2)}</pre></details>)}{r.history_analysis && <details open><summary>History availability: {r.history_analysis.availability}</summary><p>Total matching records: {r.history_analysis.total_matching_records ?? 'unknown'}</p><p>Returned category counts: {JSON.stringify(r.history_analysis.incident_type_counts)}</p><p>Amounts by currency: {JSON.stringify(r.history_analysis.amount_totals_by_currency)}</p><p>Temporal summary: {JSON.stringify(r.history_analysis.temporal_summary)}</p><ul>{[...r.history_analysis.data_limitations,...r.history_analysis.human_review_notes].map((v,i)=><li key={i}>{v}</li>)}</ul></details>}{r.risk_analysis && <section><h4>Review signals</h4><p>Severity expresses review urgency. Missing information requires verification; it does not establish a policy breach.</p>{(['priority_review','review','info'] as const).map(severity=><section key={severity}><h5>{severity.replaceAll('_',' ')}</h5>{r.risk_analysis!.signals.filter(s=>s.severity===severity).map((s,i)=><article key={`${s.code}-${i}`}><strong>{s.code}: {s.category==='information_gap' ? 'Missing information' : 'Needs verification'}</strong><p>{s.explanation}</p><p>Evidence references: {s.references.map(r=>`${r.origin}: ${r.ref}`).join('; ')}</p><p>Human verification: {s.verification_step}</p><ul>{s.limitations.map((v,j)=><li key={j}>{v}</li>)}</ul></article>)}</section>)}</section>}{r.policy_analysis && <details><summary>Policy analysis: {r.policy_analysis.status}</summary><p>Support: {r.policy_analysis.support_status} · Decision: {r.policy_analysis.decision}</p><ul>{r.policy_analysis.human_review_reasons.map((reason,i) => <li key={i}>{reason}</li>)}</ul>{r.policy_analysis.findings.map((finding,i) => <article key={i}><h4>{finding.category}</h4><p>{finding.explanation}</p><blockquote>{finding.citation.quote}</blockquote><p>Page {finding.citation.page} · {finding.citation.edition} · <a href={finding.citation.source_url} target="_blank" rel="noreferrer">Associated policy source</a></p></article>)}</details>}</article>)}<details><summary>Execution trace</summary>{result.execution_trace.map(t => <article key={t.agent}><h3>{t.agent}: {t.status}</h3><p>Dependencies: {t.dependencies.join(", ") || "none"}</p><p>{t.duration_ms.toFixed(2)} ms · {t.attempts.length} attempts</p><p>Started: {t.started_at}<br />Ended: {t.ended_at}</p></article>)}</details></section>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
