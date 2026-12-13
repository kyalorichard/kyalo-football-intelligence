"use client";

import { useEffect, useState } from "react";

type Performance = {
  available: boolean;
  settled_predictions: number;
  evaluated_1x2?: number;
  accuracy_1x2: number | null;
  brier_score_1x2: number | null;
  log_loss_1x2?: number | null;
  markets: Record<string, { evaluated: number; accuracy: number | null; brier_score?: number | null; log_loss?: number | null }>;
  chronological_evaluation?: {
    method: string;
    development_count: number;
    holdout_count: number;
    holdout: { evaluated: number; accuracy: number | null; brier_score: number | null; log_loss: number | null };
  };
  calibration?: { status: string; method: string; minimum_settled_samples_for_calibrator: number; note: string };
  competition_comparison_1x2?: Array<{ name: string; evaluated: number; accuracy: number | null; brier_score: number | null; log_loss: number | null; sample_status: string }>;
  model_comparison_1x2?: Array<{ name: string; evaluated: number; accuracy: number | null; brier_score: number | null; log_loss: number | null; sample_status: string }>;
  comparison_note?: string;
  message: string;
};

const pct = (value: number | null | undefined) =>
  typeof value === "number" && Number.isFinite(value) ? `${(value * 100).toFixed(1)}%` : "—";

export default function PerformancePage() {
  const [data, setData] = useState<Performance | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    async function load() {
      const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
      if (!base) { setError("The KFI data API has not been configured."); setLoading(false); return; }
      try {
        const response = await fetch(`${base}/v1/performance`);
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail ?? "Performance summary is unavailable.");
        if (active) setData(body);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load performance data.");
      } finally { if (active) setLoading(false); }
    }
    void load();
    return () => { active = false; };
  }, []);

  return <main className="section pageSection">
    <nav className="workspaceNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/performance">Performance</a><a href="/coverage">Coverage</a><a href="/premium/predictions">Advanced</a><a href="/dashboard">Dashboard</a></div></nav>
    <div className="eyebrow">MODEL TRANSPARENCY</div>
    <h2>Prediction performance</h2>
    <p className="sectionLead">Evaluation is calculated from stored forecasts matched to completed fixture results. Unsettled matches are excluded.</p>
    {loading ? <div className="empty"><h3>Loading evaluation…</h3></div> :
      error ? <div className="empty"><h3>Performance data unavailable</h3><p>{error}</p></div> :
      !data?.available ? <div className="empty"><h3>Not enough settled forecasts yet</h3><p>{data?.message ?? "No completed forecasts have been reconciled."}</p><p>Once completed match scores are reconciled with their original predictions, KFI will calculate historical metrics here. No accuracy figure is displayed until there are evaluated records.</p></div> :
      <>
        <div className="performanceStats">
          <div><small>1X2 accuracy</small><strong>{pct(data.accuracy_1x2)}</strong><span>{data.evaluated_1x2 ?? 0} evaluated forecasts</span></div>
          <div><small>Mean Brier score</small><strong>{data.brier_score_1x2?.toFixed(3) ?? "—"}</strong><span>Lower is better; range 0–1 for this normalized score</span></div>
          <div><small>Multiclass log loss</small><strong>{data.log_loss_1x2?.toFixed(3) ?? "—"}</strong><span>Lower is better</span></div>
          <div><small>Settled forecasts</small><strong>{data.settled_predictions}</strong><span>Reconciled against completed results</span></div>
        </div>
        <div className="matchPanel"><div className="eyebrow">OTHER MARKET EVALUATION</div><h3>Market-level accuracy</h3>
          {Object.entries(data.markets ?? {}).map(([key, value]) => <div className="performanceMarket" key={key}><span>{key === "over_2_5" ? "Over 2.5 goals" : "Both teams to score"}</span><strong>{pct(value.accuracy)}</strong><small>{value.evaluated} evaluated</small></div>)}
        </div>
        {data.chronological_evaluation && <div className="matchPanel">
          <div className="eyebrow">OUT-OF-TIME EVALUATION</div><h3>Chronological holdout</h3>
          <p>{data.chronological_evaluation.method}</p>
          <div className="performanceMarket"><span>Holdout accuracy</span><strong>{pct(data.chronological_evaluation.holdout.accuracy)}</strong><small>{data.chronological_evaluation.holdout_count} forecasts</small></div>
          <div className="performanceMarket"><span>Holdout Brier score</span><strong>{data.chronological_evaluation.holdout.brier_score?.toFixed(3) ?? "—"}</strong></div>
          <div className="performanceMarket"><span>Holdout log loss</span><strong>{data.chronological_evaluation.holdout.log_loss?.toFixed(3) ?? "—"}</strong></div>
        </div>}
        <div className="matchPanel">
          <div className="eyebrow">MODEL INTELLIGENCE</div><h3>Competition comparison (1X2)</h3>
          {(data.competition_comparison_1x2 ?? []).length === 0 ? <p>No competition-level settled forecasts yet.</p> :
            <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Competition</th><th>Evaluated</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Sample</th></tr></thead><tbody>
              {(data.competition_comparison_1x2 ?? []).map((row) => <tr key={row.name}><td>{row.name}</td><td>{row.evaluated}</td><td>{pct(row.accuracy)}</td><td>{row.brier_score?.toFixed(3) ?? "—"}</td><td>{row.log_loss?.toFixed(3) ?? "—"}</td><td>{row.sample_status === "reviewable_sample" ? "≥30" : "Limited"}</td></tr>)}
            </tbody></table></div>}
          <h3>Model-version comparison (1X2)</h3>
          {(data.model_comparison_1x2 ?? []).length === 0 ? <p>No model-version comparisons yet.</p> :
            <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Model version</th><th>Evaluated</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Sample</th></tr></thead><tbody>
              {(data.model_comparison_1x2 ?? []).map((row) => <tr key={row.name}><td>{row.name}</td><td>{row.evaluated}</td><td>{pct(row.accuracy)}</td><td>{row.brier_score?.toFixed(3) ?? "—"}</td><td>{row.log_loss?.toFixed(3) ?? "—"}</td><td>{row.sample_status === "reviewable_sample" ? "≥30" : "Limited"}</td></tr>)}
            </tbody></table></div>}
          <p className="fine">{data.comparison_note}</p>
        </div>
        {data.calibration && <div className="matchPanel">
          <div className="eyebrow">PROBABILITY CALIBRATION</div><h3>Calibration status: diagnostic only</h3>
          <p>{data.calibration.note}</p><small>Minimum engineering gate: {data.calibration.minimum_settled_samples_for_calibrator} settled observations. No calibration transform is currently applied.</small>
        </div>}
        <p className="fine">{data.message} Metrics describe historical sample performance and do not guarantee future outcomes.</p>
      </>}
  </main>;
}
