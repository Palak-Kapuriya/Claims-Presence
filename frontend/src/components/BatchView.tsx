import { useEffect, useRef, useState } from "react";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Cell } from "recharts";
import { get, post } from "../api";

interface BatchResult {
  scenario_id: string; label: string; category: string; claim_id: string;
  status: string; decision: string | null; confidence: number | null;
  guardrail_overrides: string[]; error: string | null;
}
interface Batch { status: string; total: number; done: number; results: BatchResult[] }

const DECISION_COLORS: Record<string, string> = {
  auto_proceed: "#2fbf71", request_info: "#4f9dde",
  route_to_investigation: "#e0a92e", escalate: "#e05c4b",
};

export default function BatchView() {
  const [batch, setBatch] = useState<Batch | null>(null);
  const [running, setRunning] = useState(false);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  async function start() {
    setRunning(true);
    setBatch(null);
    const { batch_id } = await post("/api/batch/run", {});
    timer.current = setInterval(async () => {
      const b = await get<Batch>(`/api/batch/${batch_id}`);
      setBatch(b);
      if (b.status === "completed") {
        if (timer.current) clearInterval(timer.current);
        setRunning(false);
      }
    }, 2000);
  }
  useEffect(() => () => { if (timer.current) clearInterval(timer.current); }, []);

  const results = batch?.results ?? [];
  const decisions = ["auto_proceed", "request_info", "route_to_investigation", "escalate"];
  const dist = decisions.map((d) => ({
    decision: d.replace(/_/g, " "),
    count: results.filter((r) => r.decision === d).length,
    fill: DECISION_COLORS[d],
  }));
  const buckets = ["<50", "50-65", "65-75", "75-85", "85+"];
  const hist = buckets.map((b) => ({ bucket: b, count: 0 }));
  for (const r of results) {
    if (r.confidence == null) continue;
    const i = r.confidence < 50 ? 0 : r.confidence < 65 ? 1 : r.confidence < 75 ? 2
      : r.confidence < 85 ? 3 : 4;
    hist[i].count++;
  }

  return (
    <div className="batch">
      <div className="batch-head">
        <button onClick={start} disabled={running}>
          {running ? `Running… ${batch?.done ?? 0}/${batch?.total ?? "?"}` : "Run all scenarios"}
        </button>
        <span className="muted">Pre-deployment simulation: every test scenario runs through
          the full pipeline; outcomes and calculated confidence are reported below.</span>
      </div>

      {results.length > 0 && (
        <>
          <div className="charts">
            <div className="chart">
              <h4>Routing decision distribution</h4>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={dist}>
                  <XAxis dataKey="decision" stroke="#8fa1bd" fontSize={11} />
                  <YAxis allowDecimals={false} stroke="#8fa1bd" />
                  <Tooltip cursor={{ fill: "#1c2534" }}
                    contentStyle={{ background: "#141a24", border: "1px solid #2a3550" }} />
                  <Bar dataKey="count">
                    {dist.map((d, i) => <Cell key={i} fill={d.fill} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <div className="chart">
              <h4>Confidence distribution (%)</h4>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={hist}>
                  <XAxis dataKey="bucket" stroke="#8fa1bd" fontSize={11} />
                  <YAxis allowDecimals={false} stroke="#8fa1bd" />
                  <Tooltip cursor={{ fill: "#1c2534" }}
                    contentStyle={{ background: "#141a24", border: "1px solid #2a3550" }} />
                  <Bar dataKey="count" fill="#4f9dde" />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          <table className="batch-table">
            <thead><tr>
              <th>Scenario</th><th>Category</th><th>Decision</th>
              <th>Confidence</th><th>Guardrails triggered</th><th>Status</th>
            </tr></thead>
            <tbody>
              {results.map((r) => (
                <tr key={r.scenario_id}>
                  <td>{r.label}</td>
                  <td><span className={`cat cat-${r.category}`}>{r.category}</span></td>
                  <td style={{ color: DECISION_COLORS[r.decision ?? ""] ?? "#ccc" }}>
                    {r.decision ?? r.error ?? "—"}</td>
                  <td>{r.confidence != null ? `${r.confidence.toFixed(1)}%` : "—"}</td>
                  <td className="small">{r.guardrail_overrides?.join("; ") || "—"}</td>
                  <td>{r.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
