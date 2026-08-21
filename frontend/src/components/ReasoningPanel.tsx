import ConfidenceCard, { type Breakdown } from "./ConfidenceCard";
import type { PipelineEvent } from "../api";

const TITLES: Record<string, string> = {
  intake: "Intake Agent",
  case_history: "Case History Agent",
  risk_assessment: "Risk Assessment Agent",
  settlement: "Settlement Estimator Agent",
  orchestrator: "Orchestrator Agent",
  investigator_brief: "Investigator Liaison — Brief",
  investigator_debrief: "Investigator Liaison — Debrief",
  adjuster_brief: "Adjuster Liaison — Brief",
  adjuster_decision: "Human Adjuster Decision",
  communication: "Communication Agent",
};

function Val({ v }: { v: any }) {
  if (v === null || v === undefined) return <em>—</em>;
  if (typeof v === "object") return <pre>{JSON.stringify(v, null, 2)}</pre>;
  return <span>{String(v)}</span>;
}

export default function ReasoningPanel({
  selected, latest,
}: {
  selected: string | null;
  latest: Record<string, PipelineEvent>;
}) {
  if (!selected) return (
    <div className="panel muted">Click any node in the flow to see that agent's
      full decision, reasoning, and its calculated confidence basis.</div>
  );
  const keys = selected === "investigator_liaison"
    ? ["investigator_brief", "investigator_debrief"]
    : selected === "adjuster_liaison" ? ["adjuster_brief"]
    : selected === "human_adjuster" ? ["adjuster_decision"]
    : selected === "human_investigator" ? ["investigator_debrief"]
    : [selected];

  const events = keys.map((k) => latest[k]).filter(Boolean);
  if (!events.length) return <div className="panel muted">This agent has not run yet for the current claim.</div>;

  return (
    <div className="panel">
      {events.map((ev) => {
        const out = ev.payload?.output ?? {};
        const conf: Breakdown | undefined = out.confidence ?? undefined;
        return (
          <div key={ev.agent ?? ""} className="reason-block">
            <h3>{TITLES[ev.agent ?? ""] ?? ev.agent}</h3>
            {ev.payload?.reasoning && (
              <div className="reasoning"><strong>Reasoning:</strong> {ev.payload.reasoning}</div>
            )}
            {conf && <ConfidenceCard breakdown={conf} />}
            <div className="kv">
              {Object.entries(out)
                .filter(([k]) => k !== "confidence" && k !== "similar_cases")
                .map(([k, v]) => (
                  <div key={k} className="kv-row">
                    <span className="kv-key">{k}</span>
                    <div className="kv-val"><Val v={v} /></div>
                  </div>
                ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
