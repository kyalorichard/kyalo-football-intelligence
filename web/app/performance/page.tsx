"use client";

import { useEffect, useState } from "react";

type Performance = {
  available: boolean;
  settled_predictions: number;
  evaluated_1x2?: number;
  accuracy_1x2: number | null;
  brier_score_1x2: number | null;
  markets: Record<string, { evaluated: number; accuracy: number | null }>;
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
    <a className="brand" href="/">KFI<span>●</span></a>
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
          <div><small>Settled forecasts</small><strong>{data.settled_predictions}</strong><span>Reconciled against completed results</span></div>
        </div>
        <div className="matchPanel"><div className="eyebrow">OTHER MARKET EVALUATION</div><h3>Market-level accuracy</h3>
          {Object.entries(data.markets ?? {}).map(([key, value]) => <div className="performanceMarket" key={key}><span>{key === "over_2_5" ? "Over 2.5 goals" : "Both teams to score"}</span><strong>{pct(value.accuracy)}</strong><small>{value.evaluated} evaluated</small></div>)}
        </div>
        <p className="fine">{data.message} Metrics describe historical sample performance and do not guarantee future outcomes.</p>
      </>}
  </main>;
}
