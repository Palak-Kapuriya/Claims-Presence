import { useMemo } from "react";
import { ReactFlow, Background, type Node, type Edge, Position, Handle } from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { confColor } from "./ConfidenceCard";

export type NodeStatus = "idle" | "running" | "done" | "waiting_human" | "failed";
export interface AgentInfo { status: NodeStatus; decision?: string; confidence?: number }

const LAYOUT: { id: string; label: string; sub: string; x: number; y: number; human?: boolean }[] = [
  { id: "intake", label: "Intake Agent", sub: "conversational FNOL", x: 0, y: 160 },
  { id: "case_history", label: "Case History", sub: "record + similar real cases", x: 200, y: 160 },
  { id: "risk_assessment", label: "Risk Assessment", sub: "severity · fraud · urgency", x: 400, y: 160 },
  { id: "settlement", label: "Settlement Estimator", sub: "range from real payouts", x: 600, y: 160 },
  { id: "orchestrator", label: "Orchestrator", sub: "conservative router", x: 800, y: 160 },
  { id: "investigator_liaison", label: "Investigator Liaison", sub: "brief ⇄ debrief", x: 700, y: 0 },
  { id: "human_investigator", label: "Human Investigator", sub: "fieldwork form", x: 480, y: 0, human: true },
  { id: "adjuster_liaison", label: "Adjuster Liaison", sub: "decision brief", x: 860, y: 320 },
  { id: "human_adjuster", label: "Human Adjuster", sub: "final authority form", x: 640, y: 320, human: true },
  { id: "communication", label: "Communication", sub: "customer message only", x: 1030, y: 160 },
];

const EDGES: [string, string, string?][] = [
  ["intake", "case_history"],
  ["case_history", "risk_assessment"],
  ["risk_assessment", "settlement"],
  ["settlement", "orchestrator"],
  ["orchestrator", "investigator_liaison", "route_to_investigation"],
  ["investigator_liaison", "human_investigator", "brief"],
  ["human_investigator", "risk_assessment", "findings → re-run"],
  ["orchestrator", "adjuster_liaison", "escalate"],
  ["adjuster_liaison", "human_adjuster", "brief"],
  ["human_adjuster", "communication", "decision"],
  ["orchestrator", "communication", "auto_proceed / request_info"],
];

function AgentNodeView({ data }: { data: any }) {
  const cls = `agent-node ${data.status}${data.human ? " human" : ""}`;
  return (
    <div className={cls}>
      <Handle type="target" position={Position.Left} style={{ opacity: 0 }} />
      <Handle type="source" position={Position.Right} style={{ opacity: 0 }} />
      <div className="an-title">{data.human ? "🧑 " : ""}{data.label}</div>
      <div className="an-sub">{data.sub}</div>
      {data.decision && <div className="an-decision">{data.decision}</div>}
      {data.confidence !== undefined && (
        <div className="an-conf" style={{ color: confColor(data.confidence) }}>
          {data.confidence.toFixed(1)}%
        </div>
      )}
      {data.status === "running" && <div className="an-spinner">thinking…</div>}
      {data.status === "waiting_human" && <div className="an-wait">awaiting human</div>}
    </div>
  );
}

const nodeTypes = { agent: AgentNodeView };

export default function FlowDiagram({
  agents, onSelect,
}: {
  agents: Record<string, AgentInfo>;
  onSelect: (id: string) => void;
}) {
  const nodes: Node[] = useMemo(() => LAYOUT.map((n) => ({
    id: n.id, type: "agent", position: { x: n.x, y: n.y },
    data: { ...n, ...(agents[n.id] ?? { status: "idle" }) },
  })), [agents]);

  const edges: Edge[] = useMemo(() => EDGES.map(([s, t, label], i) => ({
    id: `e${i}`, source: s, target: t, label,
    animated: agents[t]?.status === "running",
    style: { stroke: "#5a6b85" }, labelStyle: { fill: "#8fa1bd", fontSize: 10 },
    labelBgStyle: { fill: "#141a24" },
  })), [agents]);

  return (
    <div className="flow-wrap">
      <ReactFlow
        nodes={nodes} edges={edges} nodeTypes={nodeTypes}
        onNodeClick={(_, node) => onSelect(node.id)}
        fitView proOptions={{ hideAttribution: true }}
        nodesDraggable={false} nodesConnectable={false} zoomOnScroll={true}
      >
        <Background color="#233046" gap={24} />
      </ReactFlow>
    </div>
  );
}
