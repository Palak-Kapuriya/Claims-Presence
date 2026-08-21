import { useRef, useState } from "react";
import { post } from "../api";

const REQUIRED = ["policy_number", "peril_type", "incident_date", "location",
  "damage_description", "estimated_value"];

interface Msg { role: "user" | "agent"; text: string }

export default function IntakeChat({
  onClaimReady, prefill,
}: {
  onClaimReady: (claimId: string) => void;
  prefill: string;
}) {
  const [msgs, setMsgs] = useState<Msg[]>([
    { role: "agent", text: "Hello — I'm here to help you lodge your claim. Can you tell me what happened?" },
  ]);
  const [input, setInput] = useState("");
  const [fnol, setFnol] = useState<any>({});
  const [vague, setVague] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);
  const sessionId = useRef(`sess-${Date.now()}`);

  if (prefill && input === "" && msgs.length === 1 && !busy) setInput(prefill);

  async function send() {
    const text = input.trim();
    if (!text || busy || done) return;
    setMsgs((m) => [...m, { role: "user", text }]);
    setInput("");
    setBusy(true);
    try {
      const r = await post(`/api/intake/${sessionId.current}/message`, { message: text });
      setFnol(r.fnol);
      setVague(r.vague_fields ?? []);
      if (r.next_question) setMsgs((m) => [...m, { role: "agent", text: r.next_question }]);
      if (r.complete && r.claim_id) {
        setDone(true);
        setMsgs((m) => [...m, { role: "agent",
          text: `Thank you. Your claim has been registered as ${r.claim_id} and is moving to assessment now.` }]);
        onClaimReady(r.claim_id);
      }
    } catch (e: any) {
      setMsgs((m) => [...m, { role: "agent", text: `⚠ ${e.message}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="intake">
      <div className="chat">
        {msgs.map((m, i) => (
          <div key={i} className={`bubble ${m.role}`}>{m.text}</div>
        ))}
        {busy && <div className="bubble agent muted">…</div>}
      </div>
      <div className="chat-input">
        <textarea value={input} onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } }}
          placeholder={done ? "Intake complete" : "Describe what happened…"} disabled={done} />
        <button onClick={send} disabled={busy || done}>Send</button>
      </div>
      <div className="fnol-checklist">
        {REQUIRED.map((f) => {
          const filled = fnol[f] !== null && fnol[f] !== undefined && fnol[f] !== "";
          const isVague = vague.includes(f);
          return (
            <span key={f} className={`chip ${filled ? (isVague ? "vague" : "filled") : ""}`}
              title={filled ? String(fnol[f]) : "missing"}>
              {filled ? (isVague ? "◐" : "✓") : "○"} {f}
            </span>
          );
        })}
      </div>
    </div>
  );
}
