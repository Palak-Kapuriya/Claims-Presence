interface Factor { name: string; score: number; weight: number; evidence: string }
export interface Breakdown { percentage: number; factors: Factor[] }

const NICE: Record<string, string> = {
  data_completeness: "Data completeness",
  historical_agreement: "Historical agreement",
  internal_consistency: "Internal consistency",
  red_flag_density: "Red flags",
};

export function confColor(pct: number): string {
  if (pct >= 75) return "#2fbf71";
  if (pct >= 55) return "#e0a92e";
  return "#e05c4b";
}

export default function ConfidenceCard({ breakdown }: { breakdown: Breakdown }) {
  return (
    <div className="conf-card">
      <div className="conf-head">
        <span>Calculated confidence</span>
        <strong style={{ color: confColor(breakdown.percentage) }}>
          {breakdown.percentage.toFixed(1)}%
        </strong>
      </div>
      {breakdown.factors.map((f) => (
        <div key={f.name} className="conf-factor">
          <div className="conf-factor-row">
            <span>{NICE[f.name] ?? f.name}</span>
            <span className="conf-weight">w {f.weight.toFixed(2)}</span>
            <span>{Math.round(f.score * 100)}%</span>
          </div>
          <div className="conf-bar"><div style={{ width: `${f.score * 100}%` }} /></div>
          <div className="conf-evidence">{f.evidence}</div>
        </div>
      ))}
      <div className="conf-note">Weighted sum of the factors above — computed from data, not self-reported by the model.</div>
    </div>
  );
}
