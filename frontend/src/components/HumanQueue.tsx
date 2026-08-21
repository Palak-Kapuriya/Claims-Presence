import { useEffect, useState } from "react";
import { get, post } from "../api";

interface Pending {
  claim_id: string; role: "investigator" | "adjuster";
  fnol: any; brief: any; red_flags?: string[]; estimate?: any;
}

function InvestigatorForm({ item, onDone }: { item: Pending; onDone: () => void }) {
  const [notes, setNotes] = useState("");
  const [evidence, setEvidence] = useState("");
  const [res, setRes] = useState<Record<string, string>>(
    Object.fromEntries((item.red_flags ?? []).map((f) => [f, "inconclusive"])));
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    await post(`/api/human/investigator/${item.claim_id}`, {
      field_notes: notes, red_flag_resolutions: res, evidence_notes: evidence || null,
    });
    onDone();
  }

  return (
    <div className="human-form">
      <h4>Field investigation — {item.claim_id}</h4>
      {item.brief && (
        <div className="brief">
          <strong>What to verify:</strong>
          <ul>{item.brief.what_to_verify?.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          <strong>Open questions:</strong>
          <ul>{item.brief.open_questions?.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          <div>Priority: <b>{item.brief.priority}</b></div>
        </div>
      )}
      <label>Field notes (what you found on site / in interviews)</label>
      <textarea value={notes} onChange={(e) => setNotes(e.target.value)}
        placeholder="e.g. Inspected the property on 22 Aug. Roof damage consistent with reported storm…" />
      {(item.red_flags ?? []).length > 0 && <label>Red-flag resolutions</label>}
      {(item.red_flags ?? []).map((f) => (
        <div key={f} className="flag-row">
          <span>{f}</span>
          <select value={res[f]} onChange={(e) => setRes({ ...res, [f]: e.target.value })}>
            <option value="confirmed">confirmed</option>
            <option value="cleared">cleared</option>
            <option value="inconclusive">inconclusive</option>
          </select>
        </div>
      ))}
      <label>Evidence notes (optional)</label>
      <textarea value={evidence} onChange={(e) => setEvidence(e.target.value)} />
      <button disabled={!notes.trim() || busy} onClick={submit}>
        Submit findings → pipeline resumes
      </button>
    </div>
  );
}

function AdjusterForm({ item, onDone }: { item: Pending; onDone: () => void }) {
  const [decision, setDecision] = useState("approve");
  const [amount, setAmount] = useState<string>("");
  const [notes, setNotes] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit() {
    setBusy(true);
    await post(`/api/human/adjuster/${item.claim_id}`, {
      decision, final_amount: amount ? Number(amount) : null, notes: notes || null,
    });
    onDone();
  }

  return (
    <div className="human-form">
      <h4>Adjuster review — {item.claim_id}</h4>
      {item.brief && (
        <div className="brief">
          <p>{item.brief.case_summary}</p>
          <strong>Key risk points:</strong>
          <ul>{item.brief.key_risk_points?.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
          <p><em>{item.brief.settlement_context}</em></p>
          <strong>Options:</strong>
          <ul>{item.brief.recommendation_options?.map((x: string, i: number) => <li key={i}>{x}</li>)}</ul>
        </div>
      )}
      <label>Decision</label>
      <select value={decision} onChange={(e) => setDecision(e.target.value)}>
        <option value="approve">approve</option>
        <option value="partial_approve">partial approve</option>
        <option value="deny">deny</option>
      </select>
      <label>Final amount (optional, $)</label>
      <input type="number" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <label>Notes to include in the customer message</label>
      <textarea value={notes} onChange={(e) => setNotes(e.target.value)}
        placeholder="Customer-appropriate explanation of your decision…" />
      <button disabled={busy} onClick={submit}>Submit decision → pipeline resumes</button>
    </div>
  );
}

export default function HumanQueue({ onResumed }: { onResumed: (claimId: string) => void }) {
  const [items, setItems] = useState<Pending[]>([]);

  async function refresh() {
    try { setItems(await get<Pending[]>("/api/human/pending")); } catch { /* backend down */ }
  }
  useEffect(() => {
    refresh();
    const t = setInterval(refresh, 3000);
    return () => clearInterval(t);
  }, []);

  if (!items.length) return (
    <div className="panel muted">No claims are waiting on a human right now.
      Claims routed to investigation or escalated to an adjuster appear here.</div>
  );
  return (
    <div className="queue">
      {items.map((it) => it.role === "investigator"
        ? <InvestigatorForm key={it.claim_id} item={it}
            onDone={() => { refresh(); onResumed(it.claim_id); }} />
        : <AdjusterForm key={it.claim_id} item={it}
            onDone={() => { refresh(); onResumed(it.claim_id); }} />)}
    </div>
  );
}
