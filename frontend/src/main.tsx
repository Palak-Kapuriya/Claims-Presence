import React, { useEffect, useLayoutEffect, useRef, useState, useSyncExternalStore } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';
import {ReviewDashboard, type Brief} from './ReviewDashboard';

import {demoSession} from './session';
import {Observability} from './Observability';
import {LocalHealthStatus} from './LocalHealthStatus';
import {DemoLogin} from './DemoLogin';
import scenarios from './demoScenarios.json';
import {previewBase} from './previewConfig';
import {HostedLogin} from './HostedLogin';
const previewEnv=(import.meta as ImportMeta & {env:Record<string,string|undefined>}).env;
const hostedPreview=previewEnv.VITE_HOSTED_PREVIEW==='true';
const localDemo=(import.meta as ImportMeta & {env:{VITE_LOCAL_AUTH_DEMO?:string}}).env.VITE_LOCAL_AUTH_DEMO==='true' && ['localhost','127.0.0.1','[::1]'].includes(window.location.hostname);

type ExecutionStatus = 'completed' | 'not_configured' | 'failed' | 'timed_out' | 'blocked';
type Trace = {agent: string; status: ExecutionStatus; started_at: string; ended_at: string; duration_ms: number; dependencies: string[]; attempts: {attempt: number; status: ExecutionStatus; error_code: string | null}[]};
type DocumentInput = {document_id: string; kind: string; description: string; media_type: string; content_base64: string};
type DocumentEvidence = {document_id: string; parse_status: string; extraction_status: string; authenticity: 'not_verified'; flags: string[]; facts: unknown};
type PolicyReport = {status: string; support_status: string; decision: 'not_made'; requires_human_review: true; human_review_reasons: string[]; findings: {category: string; explanation: string; citation: {quote: string; page: number; source_url: string; edition: string}}[]};
type ReviewSignal = {code: string; explanation: string; severity: 'info' | 'review' | 'priority_review'; category: string; references: {origin: string; ref: string}[]; limitations: string[]; verification_step: string};
type HistoryReport = {availability: string; total_matching_records: number | null; incident_type_counts: Record<string,number>; amount_totals_by_currency: Record<string,string>; temporal_summary: Record<string,string | number | null>; data_limitations: string[]; human_review_notes: string[]};
type Result = { review_brief: Brief | null; claim_id: string; routing: 'human_review_required'; decision: 'not_made'; mode: 'deterministic_stub' | 'live_extraction'; agent_results: {agent: string; status: ExecutionStatus; summary: string; flags: string[]; document_evidence: DocumentEvidence[]; policy_analysis: PolicyReport | null; history_analysis: HistoryReport | null; risk_analysis: {signals: ReviewSignal[]} | null}[]; execution_trace: Trace[] };
type Selection = {insurer_id:string;product_id:string;plan_id:string;edition:string};
type Catalog = {insurers:{insurer_id:string;name:string;availability:string;products:{product_id:string;name:string;plans:{plan_id:string;name:string}[];editions:{edition:string;plan_ids:string[];source_acquisition:string;remote_bytes_verified:boolean}[]}[]}[]};
function inputText(document:DocumentInput){if(document.media_type!=='text/plain')return 'PDF bytes: consult parsed pages and provenance below.';return new TextDecoder().decode(Uint8Array.from(atob(document.content_base64),c=>c.charCodeAt(0)));}
const emptyPolicy=():Selection=>({insurer_id:'',product_id:'',plan_id:'',edition:''});
const emptyForm=()=>({claim_id:'',customer_id:'',incident_date:'',state:'ACT',incident_description:'',amount:'',incident_type:null as string|null});
const subscribeSession=(listener:()=>void)=>demoSession.subscribe(listener);
const readSessionSnapshot=()=>demoSession.snapshot;
let base='';let configurationError='';
try{base=previewBase(previewEnv,window.location.origin);}catch{configurationError='Invalid or unapproved API configuration.';}

function App() {
  const sessionVersion=useSyncExternalStore(subscribeSession,readSessionSnapshot);
  const [result,setResult]=useState<Result|null>(null);
  const [existingBrief,setExistingBrief]=useState<Brief|null>(null);
  const [error,setError]=useState('');
  const [busy,setBusy]=useState(false);const [uploading,setUploading]=useState(false);
  const [documents,setDocuments]=useState<DocumentInput[]>([]);const [kind,setKind]=useState('claim_form');
  const [policy,setPolicy]=useState<Selection>(emptyPolicy);
  const [form,setForm]=useState(emptyForm);const [scenarioId,setScenarioId]=useState('');
  const [catalog,setCatalog]=useState<Catalog|null>(null);
  const epoch=useRef(0);const controller=useRef<AbortController|null>(null);
  const clearResults=()=>{setResult(null);setExistingBrief(null);};
  const resetRequest=()=>{epoch.current++;controller.current?.abort();controller.current=null;setBusy(false);setUploading(false);clearResults();};
  useLayoutEffect(()=>{
    epoch.current++;controller.current?.abort();controller.current=null;
    // Login emits both "cleared" and "authenticated" within one credential
    // generation. Render revision must change for both so catalog loading runs.
    setResult(null);setExistingBrief(null);setDocuments([]);
    setForm(emptyForm());setScenarioId('');setPolicy(emptyPolicy());setKind('claim_form');setCatalog(null);
    setBusy(false);setUploading(false);setError(demoSession.identity?'':'Session cleared or expired. Authenticate before accessing claims.');
  },[sessionVersion]);
  useEffect(()=>{
    if(!demoSession.identity)return;
    const version=demoSession.version;const abort=new AbortController();
    void fetch(`${base}/api/v1/policies/catalog`,{redirect:'error',headers:demoSession.headers(),signal:abort.signal}).then(async response=>{
      if(!response.ok)throw Error('Registered policy catalog unavailable.');
      const data=await response.json() as Catalog;
      if(version===demoSession.version&&!abort.signal.aborted)setCatalog(data);
    }).catch(e=>{if(!abort.signal.aborted&&version===demoSession.version)setError(e instanceof Error?e.message:'Catalog unavailable.');});
    return()=>abort.abort();
  },[sessionVersion]);
  const scenario=scenarios.find(s=>s.id===scenarioId);
  const insurer=catalog?.insurers.find(i=>i.insurer_id===policy.insurer_id);
  const product=insurer?.products.find(p=>p.product_id===policy.product_id);
  const allowed=!!demoSession.identity?.permitted_claims.includes(form.claim_id);
  function editForm(change:Partial<ReturnType<typeof emptyForm>>){resetRequest();setForm(previous=>({...previous,...change}));}
  function chooseScenario(id:string){
    resetRequest();setDocuments([]);setPolicy(emptyPolicy());setError('');setScenarioId(id);setKind('claim_form');
    const selected=scenarios.find(s=>s.id===id);
    setForm(selected?{claim_id:selected.claim_id,customer_id:selected.customer_id,incident_date:selected.incident_date,state:'NSW',incident_description:selected.description,amount:String(selected.amount),incident_type:selected.incident_type}:emptyForm());
  }
  function begin(){controller.current?.abort();const abort=new AbortController();controller.current=abort;return {abort,run:++epoch.current,session:demoSession.version,redirect:'error',headers:demoSession.headers()};}
  async function uploadFiles(files:{file:File;kind:string}[]){
    if(!files.length)return;
    if(!allowed){setError('Use a claim assigned to this synthetic identity.');return;}
    if(documents.length+files.length>10){setError('Maximum 10 documents.');return;}
    const request=begin();const claimId=form.claim_id;
    const current=()=>request.run===epoch.current&&request.session===demoSession.version&&!request.abort.signal.aborted;
    setUploading(true);setError('');clearResults();
    try{
      const added:DocumentInput[]=[];
      for(const [index,item] of files.entries()){
        if(!current())return;
        if(item.file.size>512*1024)throw Error('Each file must be at most 512 KiB.');
        const id=`SYN-DOC-${Date.now()}-${index}`;
        const response=await fetch(`${base}/api/v1/documents?claim_id=${encodeURIComponent(claimId)}&document_id=${id}&kind=${item.kind}`,{redirect:'error',method:'POST',headers:{...request.headers,'Content-Type':item.file.type||(item.file.name.endsWith('.txt')?'text/plain':'application/octet-stream')},body:item.file,signal:request.abort.signal});
        if(!response.ok)throw Error(`Document could not be parsed (${response.status}). No unsupported content was attached.`);
        added.push((await response.json()).document as DocumentInput);
      }
      if(current())setDocuments(previous=>[...previous,...added]);
    }catch(e){if(current())setError(e instanceof Error?e.message:'Upload failed');}
    finally{if(current())setUploading(false);}
  }
  async function submit(event:React.FormEvent<HTMLFormElement>){
    event.preventDefault();if(!allowed){setError('Use a claim assigned to this synthetic identity.');return;}
    const request=begin();const current=()=>request.run===epoch.current&&request.session===demoSession.version&&!request.abort.signal.aborted;
    setBusy(true);setError('');clearResults();
    try{
      const response=await fetch(`${base}/api/v1/claims/triage`,{redirect:'error',method:'POST',headers:{...request.headers,'Content-Type':'application/json'},signal:request.abort.signal,
        body:JSON.stringify({claim_id:form.claim_id,insurance_type:'travel',state:form.state,incident_description:form.incident_description,claimed_amount_aud:Number(form.amount),documents,synthetic_customer_id:form.customer_id||null,incident_date:form.incident_date||null,incident_type:form.incident_type,policy_selection:Object.values(policy).some(Boolean)?policy:null})});
      if(response.status===409)throw Error('This claim is already registered. Open its existing brief; stored evidence cannot be overwritten. Use the existing brief; hosted preview records are durable and cannot be overwritten.');
      if(!response.ok)throw Error(`Request failed (${response.status}). Check the form, session and backend.`);
      const data=await response.json() as Result;if(current())setResult(data);
    }catch(e){if(current())setError(e instanceof Error?e.message:'Request failed');}
    finally{if(current())setBusy(false);}
  }
  async function openExisting(){
    if(!allowed)return;const request=begin();const current=()=>request.run===epoch.current&&request.session===demoSession.version&&!request.abort.signal.aborted;
    setBusy(true);setError('');clearResults();
    try{const response=await fetch(`${base}/api/v1/claims/${encodeURIComponent(form.claim_id)}/review-brief`,{redirect:'error',headers:request.headers,signal:request.abort.signal});
      if(!response.ok)throw Error(`Existing brief unavailable (${response.status}).`);
      const brief=await response.json() as Brief;if(current())setExistingBrief(brief);
    }catch(e){if(current())setError(e instanceof Error?e.message:'Existing brief unavailable.');}finally{if(current())setBusy(false);}
  }
  const brief=result?.review_brief??existingBrief;
  return <main><h1>Australian travel claims triage</h1><p>Synthetic demonstration only. All claims require human review. No approval or rejection is made.</p>
    {(localDemo||hostedPreview)&&<><LocalHealthStatus base={base}/>{hostedPreview?<HostedLogin base={base}/>:<DemoLogin base={base}/>}<Observability base={base}/></>}
    <section aria-label="Synthetic demonstration scenarios"><h2>Provider-disabled local demonstration</h2><p>All scenario inputs and history are synthetic. Document loading calls the real upload parser and graph; no model provider is used. Verified policy references require actual local registered PDS/model artifacts. Missing artifacts produce abstention, never substitute citations.</p>
      <label>Synthetic scenario<select aria-label="Synthetic scenario" value={scenarioId} onChange={e=>chooseScenario(e.target.value)}><option value="">Choose a synthetic example</option>{scenarios.map(s=><option key={s.id} value={s.id}>{s.title}</option>)}</select></label>
      {scenario&&<p>This example uses {scenario.claim_id}; authenticate as {scenario.subject} or an identity already permitted for that claim. No permission is granted by choosing it.</p>}
      <button type="button" disabled={!scenario||!allowed||busy||uploading} onClick={()=>{if(scenario)void uploadFiles(scenario.documents.map(d=>({kind:d.kind,file:new File([d.text],d.name,{type:'text/plain'})})));}}>Load synthetic documents</button>
    </section>
    <form key={sessionVersion} onSubmit={submit}>
      <label>Synthetic claim ID<input name="claim_id" required maxLength={100} value={form.claim_id} onChange={e=>{resetRequest();setDocuments([]);setPolicy(emptyPolicy());setForm({...form,claim_id:e.target.value});}} /></label>
      <label>Synthetic customer ID (optional)<input name="customer_id" pattern="SYN-CUST-[0-9]{3}" placeholder="SYN-CUST-001" value={form.customer_id} onChange={e=>editForm({customer_id:e.target.value})} /></label><label>Declared incident date (optional)<input name="incident_date" type="date" value={form.incident_date} onChange={e=>editForm({incident_date:e.target.value})} /></label>
      <p>Insurance type: travel · Claim amount: AUD</p>
      <label>State or territory<select name="state" value={form.state} onChange={e=>editForm({state:e.target.value})}>{['ACT','NSW','NT','QLD','SA','TAS','VIC','WA'].map(s => <option key={s}>{s}</option>)}</select></label>
      <label>Incident description<textarea name="incident_description" required minLength={10} maxLength={5000} placeholder="Use invented details only" value={form.incident_description} onChange={e=>editForm({incident_description:e.target.value})} /></label>
      <label>Claimed amount (AUD)<input name="amount" type="number" min="0.01" max="100000000" step="0.01" value={form.amount} onChange={e=>editForm({amount:e.target.value})} required /></label>
      <details open><summary>Explicit policy selection</summary><p>Choose every identifier explicitly. Registration does not establish this customer's contract or plan applicability. Empty selection abstains; no latest edition is inferred.</p>
        <label>Insurer<select aria-label="Insurer" value={policy.insurer_id} onChange={e=>{resetRequest();setPolicy({insurer_id:e.target.value,product_id:'',plan_id:'',edition:''});}}><option value="">Choose insurer</option>{catalog?.insurers.map(i=><option key={i.insurer_id} value={i.insurer_id} disabled={i.availability!=='verified'}>{i.name}</option>)}</select></label>
        <label>Product<select aria-label="Product" value={policy.product_id} onChange={e=>{resetRequest();setPolicy({...policy,product_id:e.target.value,plan_id:'',edition:''});}}><option value="">Choose product</option>{insurer?.products.map(p=><option key={p.product_id} value={p.product_id}>{p.name}</option>)}</select></label>
        <label>Plan<select aria-label="Plan" value={policy.plan_id} onChange={e=>{resetRequest();setPolicy({...policy,plan_id:e.target.value,edition:''});}}><option value="">Choose plan</option>{product?.plans.map(p=><option key={p.plan_id} value={p.plan_id}>{p.name}</option>)}</select></label>
        <label>Edition<select aria-label="Edition" value={policy.edition} onChange={e=>{resetRequest();setPolicy({...policy,edition:e.target.value});}}><option value="">Choose edition</option>{product?.editions.filter(e=>e.plan_ids.includes(policy.plan_id)).map(e=><option key={e.edition} value={e.edition}>{e.edition}{e.source_acquisition==='user_upload'?' (user upload; remote bytes unverified)':''}</option>)}</select></label>
        <button type="button" disabled={!catalog} onClick={()=>{resetRequest();setPolicy({insurer_id:'chubb-au',product_id:'leisure-travel-single-trip',plan_id:'overseas-comprehensive',edition:'prepared-2025-10-30-cah-auctis-pds-1025'});}}>Use registered Chubb synthetic example</button>
      </details>
      <fieldset disabled={uploading || busy || !demoSession.identity?.permitted_claims.length}><legend>Synthetic documents only</legend>
        <label>Declared type for next upload<select aria-label="Declared type for next upload" value={kind} onChange={e => setKind(e.target.value)}>{['claim_form','invoice','itinerary','police_report','other'].map(k => <option key={k}>{k}</option>)}</select></label>
        <label>Text or text-based PDF (512 KiB each, maximum 10 pages)<input type="file" accept=".txt,.pdf,text/plain,application/pdf" multiple onChange={e => { if(e.target.files)void uploadFiles(Array.from(e.target.files).map(file=>({file,kind}))); e.target.value = ''; }} /></label>
        {uploading && <p role="status">Parsing synthetic documents…</p>}
        <ul>{documents.map(d => <li key={d.document_id}>{d.document_id} ({d.kind}) <details><summary>View input evidence</summary><pre style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{inputText(d)}</pre></details> <button type="button" onClick={() => { setDocuments(previous => previous.filter(x => x.document_id !== d.document_id)); clearResults(); }}>Remove</button></li>)}</ul>
      </fieldset>
      <button disabled={busy || uploading || !demoSession.identity?.permitted_claims.length}>{busy ? 'Triaging…' : 'Request human triage'}</button>
    </form>
    {error && <p role="alert">{error}</p>}
    <button type="button" disabled={!allowed||busy||uploading} onClick={()=>void openExisting()}>Open existing review brief</button>
    {existingBrief&&<p>Existing immutable demo brief; no new graph execution was performed.</p>}
    {brief&&<ReviewDashboard key={`${sessionVersion}:${brief.claim_id}`} brief={brief} base={base}/>}
    {result && <section aria-live="polite"><h2>Human review required</h2><p>Claim: {result.claim_id} · Decision: {result.decision}</p>{result.agent_results.map(r => <article key={r.agent}><h3>{r.agent} agent</h3><p>{r.summary}</p><p>Status: {r.status}</p><ul>{r.flags.map(flag => <li key={flag}>{flag}</li>)}</ul>{r.document_evidence.map(d => <details key={d.document_id}><summary>{d.document_id}: {d.parse_status} / {d.extraction_status}</summary><p>Authenticity: {d.authenticity}</p><pre style={{whiteSpace: 'pre-wrap', overflowWrap: 'anywhere'}}>{JSON.stringify(d.facts, null, 2)}</pre></details>)}{r.history_analysis && <details open><summary>History availability: {r.history_analysis.availability}</summary><p>Total matching records: {r.history_analysis.total_matching_records ?? 'unknown'}</p><p>Returned category counts: {JSON.stringify(r.history_analysis.incident_type_counts)}</p><p>Amounts by currency: {JSON.stringify(r.history_analysis.amount_totals_by_currency)}</p><p>Temporal summary: {JSON.stringify(r.history_analysis.temporal_summary)}</p><ul>{[...r.history_analysis.data_limitations,...r.history_analysis.human_review_notes].map((v,i)=><li key={i}>{v}</li>)}</ul></details>}{r.risk_analysis && <section><h4>Review signals</h4><p>Severity expresses review urgency. Missing information requires verification; it does not establish a policy breach.</p>{(['priority_review','review','info'] as const).map(severity=><section key={severity}><h5>{severity.replaceAll('_',' ')}</h5>{r.risk_analysis!.signals.filter(s=>s.severity===severity).map((s,i)=><article key={`${s.code}-${i}`}><strong>{s.code}: {s.category==='information_gap' ? 'Missing information' : 'Needs verification'}</strong><p>{s.explanation}</p><p>Evidence references: {s.references.map(r=>`${r.origin}: ${r.ref}`).join('; ')}</p><p>Human verification: {s.verification_step}</p><ul>{s.limitations.map((v,j)=><li key={j}>{v}</li>)}</ul></article>)}</section>)}</section>}{r.policy_analysis && <details><summary>Policy analysis: {r.policy_analysis.status}</summary><p>Support: {r.policy_analysis.support_status} · Decision: {r.policy_analysis.decision}</p><ul>{r.policy_analysis.human_review_reasons.map((reason,i) => <li key={i}>{reason}</li>)}</ul>{r.policy_analysis.findings.map((finding,i) => <article key={i}><h4>{finding.category}</h4><p>{finding.explanation}</p><blockquote>{finding.citation.quote}</blockquote><p>Page {finding.citation.page} · {finding.citation.edition} · <a href={finding.citation.source_url} target="_blank" rel="noreferrer">Associated policy source</a></p></article>)}</details>}</article>)}<details><summary>Execution trace</summary>{result.execution_trace.map(t => <article key={t.agent}><h3>{t.agent}: {t.status}</h3><p>Dependencies: {t.dependencies.join(", ") || "none"}</p><p>{t.duration_ms.toFixed(2)} ms · {t.attempts.length} attempts</p><p>Started: {t.started_at}<br />Ended: {t.ended_at}</p></article>)}</details></section>}
  </main>;
}
createRoot(document.getElementById('root')!).render(configurationError?<main><p role="alert">{configurationError}</p></main>:<React.StrictMode><App /></React.StrictMode>);
