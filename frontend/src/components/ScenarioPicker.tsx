import { useEffect, useState } from "react";
import { get, post } from "../api";

export interface Scenario {
  id: string; label: string; category: string; first_message: string; fnol: any;
}

const CAT: Record<string, string> = {
  clear_cut: "Clear-cut", ambiguous: "Ambiguous",
  fraud_adjacent: "Fraud-adjacent", disaster: "Disaster",
};

export default function ScenarioPicker({
  onPrefill, onDirectRun,
}: {
  onPrefill: (text: string) => void;
  onDirectRun: (claimId: string) => void;
}) {
  const [scenarios, setScenarios] = useState<Scenario[]>([]);
  useEffect(() => { get<Scenario[]>("/api/scenarios").then(setScenarios).catch(() => {}); }, []);

  async function runDirect(s: Scenario) {
    const { claim_id } = await post("/api/claims/from_fnol", s.fnol);
    onDirectRun(claim_id);
  }

  return (
    <div className="scenarios">
      <h4>Test scenarios</h4>
      {scenarios.map((s) => (
        <div key={s.id} className="scenario-row">
          <span className={`cat cat-${s.category}`}>{CAT[s.category] ?? s.category}</span>
          <span className="sc-label">{s.label}</span>
          <button title="Put this scenario's opening message into the intake chat"
            onClick={() => onPrefill(s.first_message)}>chat</button>
          <button title="Skip intake and run the pipeline on the full FNOL"
            onClick={() => runDirect(s)}>run ▶</button>
        </div>
      ))}
    </div>
  );
}
