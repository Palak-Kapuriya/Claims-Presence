import { useCallback, useRef, useState } from "react";
import ColdStartBanner from "./components/ColdStartBanner";
import { openEvents, post, type PipelineEvent } from "./api";
import FlowDiagram, { type AgentInfo } from "./components/FlowDiagram";
import ReasoningPanel from "./components/ReasoningPanel";
import IntakeChat from "./components/IntakeChat";
import ScenarioPicker from "./components/ScenarioPicker";
import HumanQueue from "./components/HumanQueue";
import BatchView from "./components/BatchView";
import "./index.css";

const NODE_OF: Record<string, string> = {
  intake: "intake", case_history: "case_history", risk_assessment: "risk_assessment",
  settlement: "settlement", orchestrator: "orchestrator",
  investigator_brief: "investigator_liaison", investigator_debrief: "investigator_liaison",
  adjuster_brief: "adjuster_liaison", adjuster_decision: "human_adjuster",
  communication: "communication",
};

function decisionLabel(agent: string, out: any): string | undefined {
  if (agent === "orchestrator") return out.decision;
  if (agent === "risk_assessment")
    return `sev ${out.severity?.level} · fraud ${out.fraud_likelihood?.level} · urg ${out.urgency?.level}`;
  if (agent === "settlement")
    return `$${Math.round(out.range_low).toLocaleString()}–$${Math.round(out.range_high).toLocaleString()}`;
  if (agent === "communication") return "message drafted";
  if (agent === "adjuster_decision") return out.decision;
  return undefined;
}

export default function App() {
  const [tab, setTab] = useState<"live" | "human" | "batch">("live");
  const [claimId, setClaimId] = useState<string | null>(null);
  const [agents, setAgents] = useState<Record<string, AgentInfo>>({});
  const [latest, setLatest] = useState<Record<string, PipelineEvent>>({});
  const [selected, setSelected] = useState<string | null>(null);
  const [status, setStatus] = useState<string>("");
  const [prefill, setPrefill] = useState("");
  const closeRef = useRef<() => void>(() => {});

  const handleEvent = useCallback((ev: PipelineEvent) => {
    setAgents((prev) => {
      const next = { ...prev };
      const node = ev.agent ? NODE_OF[ev.agent] : undefined;
      if (ev.type === "agent_started" && node) {
        next[node] = { ...next[node], status: "running" };
      } else if ((ev.type === "agent_completed" || ev.type === "intake_completed") && node) {
        const out = ev.payload?.output ?? ev.payload ?? {};
        next[node] = {
          status: "done",
          decision: decisionLabel(ev.agent!, out),
          confidence: out.confidence?.percentage,
        };
        if (ev.agent === "investigator_debrief") next["human_investigator"] = { status: "done" };
      } else if (ev.type === "pipeline_paused") {
        const who = ev.payload?.awaiting === "investigator" ? "human_investigator" : "human_adjuster";
        next[who] = { ...next[who], status: "waiting_human" };
        setStatus(`paused — awaiting human ${ev.payload?.awaiting}`);
      } else if (ev.type === "pipeline_resumed") {
        setStatus("resumed");
      } else if (ev.type === "pipeline_completed") {
        setStatus(`completed — ${ev.payload?.final}`);
      } else if (ev.type === "pipeline_failed") {
        setStatus(`failed: ${ev.payload?.error}`);
      }
      return next;
    });
    if (ev.type === "agent_completed" || ev.type === "intake_completed") {
      setLatest((prev) => ({ ...prev, [ev.agent!]: ev }));
    }
  }, []);

  const watchClaim = useCallback((id: string, alreadyRunning = false) => {
    closeRef.current();
    setClaimId(id);
    setAgents({ intake: { status: "done" } });
    setLatest({});
    setStatus(alreadyRunning ? "running" : "starting pipeline…");
    closeRef.current = openEvents(id, handleEvent, () => {});
    if (!alreadyRunning) {
      post(`/api/claims/${id}/run`).then(() => setStatus("running"))
        .catch((e) => setStatus(`failed to start: ${e.message}`));
    }
  }, [handleEvent]);

  return (
    <div className="app">
      <ColdStartBanner />
      <header>
        <h1>Claims Presence <span className="tag">agentic FNOL discovery prototype</span></h1>
        <nav>
          <button className={tab === "live" ? "on" : ""} onClick={() => setTab("live")}>Live Claim</button>
          <button className={tab === "human" ? "on" : ""} onClick={() => setTab("human")}>Human Queue</button>
          <button className={tab === "batch" ? "on" : ""} onClick={() => setTab("batch")}>Batch Simulation</button>
        </nav>
        {claimId && <span className="claim-chip">{claimId} · {status}</span>}
      </header>

      {tab === "live" && (
        <div className="live-grid">
          <aside>
            <IntakeChat prefill={prefill} onClaimReady={(id) => watchClaim(id)} />
            <ScenarioPicker
              onPrefill={setPrefill}
              onDirectRun={(id) => watchClaim(id)} />
          </aside>
          <main>
            <FlowDiagram agents={agents} onSelect={setSelected} />
            <ReasoningPanel selected={selected} latest={latest} />
          </main>
        </div>
      )}
      {tab === "human" && (
        <HumanQueue onResumed={(id) => { setTab("live"); watchClaim(id, true); }} />
      )}
      {tab === "batch" && <BatchView />}
    </div>
  );
}
