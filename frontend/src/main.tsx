import React, { useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

type ExecutionStatus = 'completed' | 'not_configured' | 'failed' | 'timed_out' | 'blocked';
type Trace = {agent: string; status: ExecutionStatus; started_at: string; ended_at: string; duration_ms: number; dependencies: string[]; attempts: {attempt: number; status: ExecutionStatus; error_code: string | null}[]};
type DocumentInput = {document_id: string; kind: string; description: string; media_type: string; content_base64: string};
type DocumentEvidence = {document_id: string; parse_status: string; extraction_status: string; authenticity: 'not_verified'; flags: string[]; facts: unknown};
type PolicyReport = {status: string; support_status: string; decision: 'not_made'; requires_human_review: true; human_review_reasons: string[]; findings: {category: string; explanation: string; citation: {quote: string; page: number; source_url: string; edition: string}}[]};
type Result = { claim_id: string; routing: 'human_review_required'; decision: 'not_made'; mode: 'deterministic_stub' | 'live_extraction'; agent_results: {agent: string; status: ExecutionStatus; summary: string; flags: string[]; document_evidence: DocumentEvidence[]; policy_analysis: PolicyReport | null}[]; execution_trace: Trace[] };
const base = (import.meta as ImportMeta & {env: {VITE_API_BASE?: string}}).env.VITE_API_BASE ?? 'http://localhost:8000';

function App() {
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
    setUploading(true); setError(''); setResult(null);
    try {
      const added: DocumentInput[] = [];
      for (const [index, file] of Array.from(files).entries()) {
        if (file.size > 512 * 1024) throw new Error('Each file must be at most 512 KiB.');
        const id = `SYN-DOC-${Date.now()}-${index}`;
        const response = await fetch(`${base}/api/v1/documents?document_id=${id}&kind=${kind}`, {
          method: 'POST', headers: {'Content-Type': file.type || (file.name.endsWith('.txt') ? 'text/plain' : 'application/octet-stream')}, body: file,
        });
        if (!response.ok) throw new Error(`Document could not be parsed: ${JSON.stringify((await response.json()).detail)}`);
        added.push((await response.json()).document as DocumentInput);
      }
      setDocuments(previous => [...previous, ...added]);
    } catch (e) { setError(e instanceof Error ? e.message : 'Upload failed'); }
    finally { setUploading(false); }
  }
  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError(''); setResult(null);
    try {
      const response = await fetch(`${base}/api/v1/claims/triage`, {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({claim_id: form.get('claim_id'), insurance_type: 'travel', state: form.get('state'), incident_description: form.get('incident_description'), claimed_amount_aud: Number(form.get('amount')), documents, policy_selection: Object.values(policy).some(Boolean) ? policy : null}),
      });
      if (!response.ok) throw new Error(`Request failed (${response.status}). Check the form and backend.`);
      setResult(await response.json() as Result);
    } catch (e) { setError(e instanceof Error ? e.message : 'Request failed'); }
    finally { setBusy(false); }
  }
  return <main><h1>Australian travel claims triage</h1><p>Synthetic demonstration only. All claims require human review. No approval or rejection is made.</p>
    <form onSubmit={submit}>
      <label>Synthetic claim ID<input name="claim_id" required maxLength={100} defaultValue="SYN-001" /></label>
      <p>Insurance type: travel · Claim amount: AUD</p>
      <label>State or territory<select name="state">{['ACT','NSW','NT','QLD','SA','TAS','VIC','WA'].map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Incident description<textarea name="incident_description" required minLength={10} maxLength={5000} placeholder="Use invented details only" /></label>
      <label>Claimed amount (AUD)<input name="amount" type="number" min="0.01" max="100000000" step="0.01" required /></label>
      <details><summary>Explicit policy selection</summary><p>Enter registered identifiers. These do not establish the customer's actual contract. Empty selection produces human-review abstention.</p>
        {(Object.keys(policy) as (keyof typeof policy)[]).map(key => <label key={key}>{key}<input value={policy[key]} maxLength={150} onChange={e => setPolicy(previous => ({...previous, [key]: e.target.value}))} /></label>)}
        <button type="button" onClick={() => setPolicy({insurer_id: 'chubb-au', product_id: 'leisure-travel-single-trip', plan_id: 'overseas-comprehensive', edition: 'prepared-2025-10-30-cah-auctis-pds-1025'})}>Use registered Chubb synthetic example</button>
      </details>
      <fieldset disabled={uploading || busy}><legend>Synthetic documents only</legend>
        <label>Declared type for next upload<select value={kind} onChange={e => setKind(e.target.value)}>{['claim_form','invoice','itinerary','police_report','other'].map(k => <option key={k}>{k}</option>)}</select></label>
        <label>Text or text-based PDF (512 KiB each, maximum 10 pages)<input type="file" accept=".txt,.pdf,text/plain,application/pdf" multiple onChange={e => { void upload(e.target.files); e.target.value = ''; }} /></label>
        {uploading && <p role="status">Parsing synthetic documents…</p>}
        <ul>{documents.map(d => <li key={d.document_id}>{d.document_id} ({d.kind}) <button type="button" onClick={() => { setDocuments(previous => previous.filter(x => x.document_id !== d.document_id)); setResult(null); }}>Remove</button></li>)}</ul>
      </fieldset>
      <button disabled={busy || uploading}>{busy ? 'Triaging…' : 'Request human triage'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    {result && <section aria-live="polite"><h2>Human review required</h2><p>Claim: {result.claim_id} · Decision: {result.decision}</p>{result.agent_results.map(r => <article key={r.agent}><h3>{r.agent} agent</h3><p>{r.summary}</p><p>Status: {r.status}</p><ul>{r.flags.map(flag => <li key={flag}>{flag}</li>)}</ul>{r.document_evidence.map(d => <details key={d.document_id}><summary>{d.document_id}: {d.parse_status} / {d.extraction_status}</summary><p>Authenticity: {d.authenticity}</p><pre style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>{JSON.stringify(d.facts, null, 2)}</pre></details>)}{r.policy_analysis && <details><summary>Policy analysis: {r.policy_analysis.status}</summary><p>Support: {r.policy_analysis.support_status} · Decision: {r.policy_analysis.decision}</p><ul>{r.policy_analysis.human_review_reasons.map((reason,i) => <li key={i}>{reason}</li>)}</ul>{r.policy_analysis.findings.map((finding,i) => <article key={i}><h4>{finding.category}</h4><p>{finding.explanation}</p><blockquote>{finding.citation.quote}</blockquote><p>Page {finding.citation.page} · {finding.citation.edition} · <a href={finding.citation.source_url} target="_blank" rel="noreferrer">Associated policy source</a></p></article>)}</details>}</article>)}<details><summary>Execution trace</summary>{result.execution_trace.map(t => <article key={t.agent}><h3>{t.agent}: {t.status}</h3><p>Dependencies: {t.dependencies.join(", ") || "none"}</p><p>{t.duration_ms.toFixed(2)} ms · {t.attempts.length} attempts</p><p>Started: {t.started_at}<br />Ended: {t.ended_at}</p></article>)}</details></section>}
  </main>;
}
createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
