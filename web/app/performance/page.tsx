"use client";

import WorkspaceNav from "@/components/WorkspaceNav";

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";
import AdSlot from "@/components/AdSlot";

type Backtest = {
  available: boolean;
  message: string;
  evaluation?: "walk_forward" | "season_holdout" | "market_walk_forward" | "market_specialist_walk_forward" | "market_expanding" | "market_season_holdout" | "market_calibrated_holdout";
  status?: string;
  promotion_eligible?: boolean;
  train_rows?: number;
  calibration_rows?: number;
  test_rows?: number;
  windows?: { train_start?: string; train_end?: string; calibration_start?: string; calibration_end?: string; test_start?: string; test_end?: string };
  markets?: Record<string, { label?: string; status?: string; raw?: { brier_score?: number; log_loss?: number; ece?: number }; calibrated?: { brier_score?: number; log_loss?: number; ece?: number } }> | Array<{ market?: string; n_test?: number; brier?: number; log_loss?: number; accuracy?: number; mean_probability?: number; observed_rate?: number; period_start?: string; period_end?: string }>;
  specialist_markets?: Array<{ market: string; market_type: string; league_id: string | number; n_test: number; brier?: number; log_loss: number; accuracy?: number; mae?: number; rmse?: number; forecast_distribution?: string[]; mean_probability?: number; observed_rate?: number | null; calibration_error_ece?: number | null; accuracy_ci_low?: number; accuracy_ci_high?: number; evidence_gate: string; calibration_status: string; training_n_min: number; training_n_max: number; period_start: string; period_end: string }>;
  fold_count?: number;
  folds?: Array<{ fold?: number; season?: string; status?: string; train_rows?: number; holdout_rows?: number; train_start?: string; train_end?: string; holdout_start?: string; holdout_end?: string; promotion_eligible?: boolean; markets?: Record<string, { label?: string; status?: string; train_rows?: number; holdout_rows?: number; accuracy?: number; brier_score?: number; log_loss?: number; calibration_bins?: Array<{ lower: number; upper: number; n: number; mean_predicted: number; observed_rate: number }> }> }>;
  holdout_season?: string;
  training_seasons?: string[];
  n_test?: number;
  brier?: number;
  log_loss?: number;
  accuracy?: number;
  competition_count?: number;
  period_start?: string;
  period_end?: string;
  method?: string;
  completed_catalogue_rows?: number;
  usable_completed_fixtures?: number;
  evaluated_fixtures?: number;
  forecast_rows?: number;
  competition_filter?: string | null;
  models?: Array<{ model: string; n_test: number; accuracy: number; brier: number; log_loss: number; period_start: string; period_end: string }>;
  paired_comparisons?: Array<{ model_a: string; model_b: string; n_paired: number; mean_delta_brier_a_minus_b: number; mean_delta_log_loss_a_minus_b: number; mean_delta_accuracy_a_minus_b: number }>;
  comparison_note?: string;
  competition_results?: Array<{ league_id: string; n_test: number; brier: number; log_loss: number; accuracy: number; training_n: number }>;
};
type Performance = {
  available: boolean;
  settled_predictions: number;
  evaluated_1x2?: number;
  accuracy_1x2: number | null;
  brier_score_1x2: number | null;
  log_loss_1x2?: number | null;
  markets: Record<string, { evaluated: number; accuracy?: number | null; top_candidate_hit_rate?: number | null; brier_score?: number | null; log_loss?: number | null; mae?: number | null; rmse?: number | null }>;
  chronological_evaluation?: {
    method: string;
    development_count: number;
    holdout_count: number;
    holdout: { evaluated: number; accuracy: number | null; brier_score: number | null; log_loss: number | null; expected_calibration_error?: number | null; reliability?: Array<{ lower: number; upper: number; count: number; mean_confidence: number | null; observed_frequency: number | null }> };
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
  const [backtest, setBacktest] = useState<Backtest | null>(null);
  const [backtestLoading, setBacktestLoading] = useState(false);
  const [backtestError, setBacktestError] = useState("");
  const [backtestCompetition, setBacktestCompetition] = useState("");
  const [backtestWindow, setBacktestWindow] = useState("100");
  const [backtestEvaluation, setBacktestEvaluation] = useState<"walk_forward" | "season_holdout" | "market_walk_forward" | "market_specialist_walk_forward" | "market_expanding" | "market_season_holdout" | "market_calibrated_holdout">("walk_forward");
  const [holdoutSeason, setHoldoutSeason] = useState("");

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

  async function runBacktest() {
    const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
    if (!base) { setBacktestError("The KFI data API has not been configured."); return; }
    setBacktestLoading(true);
    setBacktestError("");
    setBacktest(null);
    const params = new URLSearchParams({ max_test: backtestWindow, minimum_train: "30", evaluation: backtestEvaluation });
    if (backtestEvaluation === "season_holdout" && holdoutSeason.trim()) params.set("holdout_season", holdoutSeason.trim());
    if (backtestCompetition) params.set("competition", backtestCompetition);
    try {
      const { data: sessionData, error: sessionError } = await supabaseBrowser().auth.getSession();
      if (sessionError) throw sessionError;
      const token = sessionData.session?.access_token;
      if (!token) throw new Error("Sign in to run the research backtest.");
      const response = await fetch(`${base}/v1/backtest?${params.toString()}`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Walk-forward evaluation could not be completed.");
      setBacktest(body);
    } catch (e) {
      setBacktestError(e instanceof Error ? e.message : "Walk-forward evaluation could not be completed.");
    } finally { setBacktestLoading(false); }
  }

  return <main className="section pageSection">
    <WorkspaceNav />
    <div className="eyebrow">MODEL TRANSPARENCY</div>
    <h2>Prediction performance</h2>
    <p className="sectionLead">Evaluation is calculated from stored forecasts matched to completed fixture results. Unsettled matches are excluded.</p>
    <AdSlot placement="performance" />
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
          {Object.entries(data.markets ?? {}).map(([key, value]) => {
            const goal = key.match(/^(over|under)_(0_5|1_5|2_5|3_5|4_5|5_5)$/);
            const marketLabels: Record<string, string> = {
              btts_yes: "Both teams to score — Yes",
              btts_no: "Both teams to score — No",
              double_chance_1x: "Double chance — Home or Draw",
              double_chance_x2: "Double chance — Draw or Away",
              double_chance_12: "Double chance — Home or Away",
              correct_score_top_candidates: "Correct score — top candidate hit rate",
              total_corners: "Total corners — expected count",
              total_yellow_cards: "Yellow cards — expected count",
              total_red_cards: "Red cards — expected count",
            };
            const label = goal
              ? `${goal[1] === "over" ? "Over" : "Under"} ${goal[2].replace("_", ".")} goals`
              : (marketLabels[key] ?? key.replaceAll("_", " "));
            const scoreHit = key === "correct_score_top_candidates";
            return <div className="performanceMarket" key={key}>
              <span>{label}</span>
              <strong>{scoreHit ? pct(value.top_candidate_hit_rate) : typeof value.accuracy === "number" ? pct(value.accuracy) : typeof value.mae === "number" ? value.mae.toFixed(2) + " MAE" : "—"}</strong>
              <small>{value.evaluated} evaluated{typeof value.brier_score === "number" ? ` · Brier ${value.brier_score.toFixed(3)}` : typeof value.rmse === "number" ? ` · RMSE ${value.rmse.toFixed(2)}` : ""}</small>
            </div>;
          })}
        </div>
        {data.chronological_evaluation && <div className="matchPanel">
          <div className="eyebrow">OUT-OF-TIME EVALUATION</div><h3>Chronological holdout</h3>
          <p>{data.chronological_evaluation.method}</p>
          <div className="performanceMarket"><span>Holdout accuracy</span><strong>{pct(data.chronological_evaluation.holdout.accuracy)}</strong><small>{data.chronological_evaluation.holdout_count} forecasts</small></div>
          <div className="performanceMarket"><span>Holdout Brier score</span><strong>{data.chronological_evaluation.holdout.brier_score?.toFixed(3) ?? "—"}</strong></div>
          <div className="performanceMarket"><span>Holdout log loss</span><strong>{data.chronological_evaluation.holdout.log_loss?.toFixed(3) ?? "—"}</strong></div>
          <div className="performanceMarket"><span>Expected calibration error (ECE)</span><strong>{data.chronological_evaluation.holdout.expected_calibration_error?.toFixed(3) ?? "—"}</strong><small>Lower is better; 0 indicates alignment within the five confidence bands.</small></div>
          <h3>Holdout probability reliability</h3>
          <p className="fine">Predicted confidence is compared with the observed hit frequency in each bin. Empty bins are not interpreted.</p>
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Confidence band</th><th>Forecasts</th><th>Mean confidence</th><th>Observed hit rate</th></tr></thead><tbody>
            {(data.chronological_evaluation.holdout.reliability ?? []).map((bin) => <tr key={bin.lower}>
              <td>{Math.round(bin.lower * 100)}–{Math.round(bin.upper * 100)}%</td><td>{bin.count}</td>
              <td>{pct(bin.mean_confidence)}</td><td>{pct(bin.observed_frequency)}</td>
            </tr>)}
          </tbody></table></div>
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
        <div className="matchPanel backtestPanel">
          <div className="eyebrow">RESEARCH WORKBENCH</div>
          <h3>Model backtesting and season holdout</h3>
          <p className="sectionLead">Compare chronological walk-forward evaluation, specialist probability and event-count markets, calibration research and strict unseen-season holdouts. All backtests are research-only and leave the production prediction engine unchanged.</p>
          <div className="backtestControls">
            <label>Evaluation method
              <select value={backtestEvaluation} onChange={(e) => setBacktestEvaluation(e.target.value as "walk_forward" | "season_holdout" | "market_walk_forward" | "market_specialist_walk_forward" | "market_expanding" | "market_season_holdout" | "market_calibrated_holdout")}>
                <option value="walk_forward">Walk-forward</option>
                <option value="season_holdout">Deterministic season holdout</option>
                <option value="market_walk_forward">Market-specific — goals and BTTS</option>
                <option value="market_expanding">Advanced ML — expanding windows</option>
                <option value="market_season_holdout">Advanced ML — season holdout</option>
                <option value="market_specialist_walk_forward">Specialist markets — all core markets</option>
                <option value="market_calibrated_holdout">Advanced ML — calibrated final test</option>
              </select>
            </label>
            {backtestEvaluation === "season_holdout" && <label>Holdout season (optional)
              <input value={holdoutSeason} onChange={(e) => setHoldoutSeason(e.target.value)} placeholder="Latest available season" />
            </label>}
            <label>Competition
              <select value={backtestCompetition} onChange={(e) => setBacktestCompetition(e.target.value)}>
                <option value="">All competitions</option>
                {(data.competition_comparison_1x2 ?? []).map((row) => <option key={row.name} value={row.name}>{row.name}</option>)}
              </select>
            </label>
            <label>Recent test fixtures
              <select value={backtestWindow} onChange={(e) => setBacktestWindow(e.target.value)}>
                <option value="50">50</option><option value="100">100</option><option value="150">150</option>
              </select>
            </label>
            <button className="checkoutButton" type="button" onClick={runBacktest} disabled={backtestLoading}>
              {backtestLoading ? "Running evaluation…" : "Run backtest"}
            </button>
          </div>
          {backtestError && <p className="error">{backtestError}</p>}
          {backtest && (!backtest.available ? <div className="empty"><h3>Backtest not available yet</h3><p>{backtest.message}</p><small>{backtest.usable_completed_fixtures ?? 0} usable completed fixtures in the catalogue.</small></div> :
            backtest.evaluation === "market_walk_forward" ? <>
              <div className="backtestSummary">
                <div><small>Evaluated market groups</small><strong>{Array.isArray(backtest.markets) ? backtest.markets.length : 0}</strong></div>
                <div><small>Completed catalogue rows</small><strong>{backtest.usable_completed_fixtures ?? 0}</strong></div>
                <div><small>Test window</small><strong>{backtestWindow} fixtures</strong></div>
                <div><small>Promotion status</small><strong>Not eligible</strong></div>
              </div>
              <p>{backtest.message}</p>
              <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Market</th><th>Fixtures</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Mean probability</th><th>Observed rate</th><th>Evaluation period</th></tr></thead><tbody>
                {(Array.isArray(backtest.markets) ? backtest.markets : []).map((row, index) => <tr key={row.market ?? index}>
                  <td>{row.market ?? "Market"}</td><td>{row.n_test ?? 0}</td><td>{pct(row.accuracy)}</td>
                  <td>{typeof row.brier === "number" ? row.brier.toFixed(4) : "—"}</td>
                  <td>{typeof row.log_loss === "number" ? row.log_loss.toFixed(4) : "—"}</td>
                  <td>{pct(row.mean_probability)}</td><td>{pct(row.observed_rate)}</td>
                  <td>{row.period_start?.slice(0,10) ?? "—"} – {row.period_end?.slice(0,10) ?? "—"}</td>
                </tr>)}
              </tbody></table></div>
              <p className="fine">These chronological market-specific diagnostics cover goal totals and BTTS. They are not calibrated probabilities and do not change the production prediction engine.</p>
            </> : backtest.evaluation === "market_specialist_walk_forward" ? <>
              <div className="backtestSummary">
                <div><small>Evaluated market cohorts</small><strong>{backtest.specialist_markets?.length ?? 0}</strong></div>
                <div><small>Test forecast rows</small><strong>{backtest.specialist_markets?.reduce((sum, row) => sum + row.n_test, 0) ?? 0}</strong></div>
                <div><small>Minimum sample gate</small><strong>100 / market</strong></div>
                <div><small>Promotion status</small><strong>Not eligible</strong></div>
              </div>
              <p>{backtest.message}</p>
              <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Market</th><th>Type</th><th>Competition</th><th>Fixtures</th><th>Accuracy / MAE</th><th>Brier / RMSE</th><th>Log loss</th><th>ECE</th><th>95% accuracy CI</th><th>Distribution</th><th>Evidence</th></tr></thead><tbody>
                {(backtest.specialist_markets ?? []).map((row) => <tr key={row.market + String(row.league_id)}>
                  <td>{row.market}</td><td>{row.market_type}</td><td>{row.league_id}</td><td>{row.n_test}</td>
                  <td>{row.market_type === "count" ? (row.mae?.toFixed(3) ?? "—") : pct(row.accuracy)}</td>
                  <td>{row.market_type === "count" ? (row.rmse?.toFixed(3) ?? "—") : (row.brier?.toFixed(4) ?? "—")}</td>
                  <td>{row.log_loss.toFixed(4)}</td>
                  <td>{row.market_type === "count" ? "—" : (row.calibration_error_ece?.toFixed(4) ?? "—")}</td>
                  <td>{row.market_type === "count" ? "—" : `${pct(row.accuracy_ci_low)} – ${pct(row.accuracy_ci_high)}`}</td>
                  <td>{row.forecast_distribution?.join(", ") ?? "—"}</td>
                  <td>{row.evidence_gate === "pass" ? "Sample threshold met" : "Insufficient sample"}</td>
                </tr>)}
              </tbody></table></div>
              <p className="fine">Core probability markets and event-count markets are evaluated separately. Corners and card counts appear only where complete event statistics exist in both historical training context and the test fixture. Count-market MAE, RMSE and distribution log loss are not probability-calibration metrics. All results are research-only and do not enable production event-market predictions.</p>
            </> : backtest.evaluation === "market_calibrated_holdout" ? <>
              <div className="backtestSummary">
                <div><small>Training rows</small><strong>{backtest.train_rows ?? 0}</strong></div>
                <div><small>Calibration rows</small><strong>{backtest.calibration_rows ?? 0}</strong></div>
                <div><small>Untouched test rows</small><strong>{backtest.test_rows ?? 0}</strong></div>
                <div><small>Promotion status</small><strong>Not eligible</strong></div>
              </div>
              <p>{backtest.message}</p>
              {backtest.windows && <p className="fine">Training: {backtest.windows.train_start?.slice(0,10)} – {backtest.windows.train_end?.slice(0,10)} · Calibration: {backtest.windows.calibration_start?.slice(0,10)} – {backtest.windows.calibration_end?.slice(0,10)} · Final test: {backtest.windows.test_start?.slice(0,10)} – {backtest.windows.test_end?.slice(0,10)}</p>}
              <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Market</th><th>Raw Brier</th><th>Calibrated Brier</th><th>Raw log loss</th><th>Calibrated log loss</th><th>Raw ECE</th><th>Calibrated ECE</th><th>Status</th></tr></thead><tbody>
                {Object.entries(Array.isArray(backtest.markets) ? {} : backtest.markets ?? {}).map(([key, market]) => <tr key={key}><td>{market.label ?? key.replaceAll("_", " ")}</td><td>{market.raw?.brier_score?.toFixed(3) ?? "—"}</td><td>{market.calibrated?.brier_score?.toFixed(3) ?? "—"}</td><td>{market.raw?.log_loss?.toFixed(3) ?? "—"}</td><td>{market.calibrated?.log_loss?.toFixed(3) ?? "—"}</td><td>{market.raw?.ece?.toFixed(3) ?? "—"}</td><td>{market.calibrated?.ece?.toFixed(3) ?? "—"}</td><td>{market.status ?? "—"}</td></tr>)}
              </tbody></table></div>
              <p className="fine">Platt calibration is fitted only on the middle window. Metrics are computed on the later untouched test window; calibration is experimental and does not alter production predictions.</p>
            </> : (backtest.evaluation === "market_expanding" || backtest.evaluation === "market_season_holdout") ? <>
              <div className="backtestSummary">
                <div><small>Valid research folds</small><strong>{backtest.fold_count ?? 0}</strong></div>
                <div><small>Evaluation mode</small><strong>{backtest.evaluation === "market_expanding" ? "Expanding window" : "Season holdout"}</strong></div>
                <div><small>Promotion status</small><strong>Not eligible</strong></div>
              </div>
              <p>{backtest.message}</p>
              {(backtest.folds ?? []).map((fold, index) => <section className="matchPanel" key={String(fold.season ?? fold.fold ?? index)}>
                <h3>{fold.season ? "Season " + fold.season : "Evaluation fold " + String(fold.fold ?? index + 1)}</h3>
                <p className="fine">Status: {fold.status ?? "research_only"} · Training rows: {fold.train_rows ?? 0} · Holdout rows: {fold.holdout_rows ?? 0}</p>
                {fold.train_end && fold.holdout_start && <p className="fine">Training: {fold.train_start?.slice(0,10)} – {fold.train_end.slice(0,10)} · Holdout: {fold.holdout_start.slice(0,10)} – {fold.holdout_end?.slice(0,10)}</p>}
                {fold.markets && <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Market</th><th>Training</th><th>Holdout</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Status</th></tr></thead><tbody>
                  {Object.entries(fold.markets).map(([key, market]) => <tr key={key}><td>{market.label ?? key.replaceAll("_", " ")}</td><td>{market.train_rows ?? fold.train_rows ?? "—"}</td><td>{market.holdout_rows ?? fold.holdout_rows ?? "—"}</td><td>{pct(market.accuracy)}</td><td>{market.brier_score?.toFixed(3) ?? "—"}</td><td>{market.log_loss?.toFixed(3) ?? "—"}</td><td>{market.status ?? "—"}</td></tr>)}
                </tbody></table></div>}
              </section>)}
              <p className="fine">Experimental HistGradientBoosting results are research diagnostics only. No calibrator or production model is changed by this evaluation.</p>
            </> : backtest.evaluation === "season_holdout" ? <>
              <div className="backtestSummary">
                <div><small>Held-out season</small><strong>{backtest.holdout_season}</strong></div>
                <div><small>Test fixtures</small><strong>{backtest.n_test}</strong></div>
                <div><small>Competitions evaluated</small><strong>{backtest.competition_count}</strong></div>
                <div><small>Accuracy</small><strong>{pct(backtest.accuracy)}</strong></div>
              </div>
              <p>{backtest.message}</p>
              <p className="fine">Training seasons: {(backtest.training_seasons ?? []).join(", ") || "Not reported"} · Brier {backtest.brier?.toFixed(3) ?? "—"} · Log loss {backtest.log_loss?.toFixed(3) ?? "—"}</p>
              <h3>Season holdout by competition</h3>
              <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Competition ID</th><th>Test fixtures</th><th>Training fixtures</th><th>Accuracy</th><th>Brier</th><th>Log loss</th></tr></thead><tbody>
                {(backtest.competition_results ?? []).map((row) => <tr key={row.league_id}><td>{row.league_id}</td><td>{row.n_test}</td><td>{row.training_n}</td><td>{pct(row.accuracy)}</td><td>{row.brier.toFixed(3)}</td><td>{row.log_loss.toFixed(3)}</td></tr>)}
              </tbody></table></div>
              <p className="fine">A season holdout is an unseen-season research diagnostic. It is not evidence of calibrated probabilities or guaranteed future performance.</p>
            </> : <>
              <div className="backtestSummary">
                <div><small>Test fixtures</small><strong>{backtest.evaluated_fixtures}</strong></div>
                <div><small>Model forecast rows</small><strong>{backtest.forecast_rows}</strong></div>
                <div><small>Completed records</small><strong>{backtest.usable_completed_fixtures}</strong></div>
              </div>
              <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Model variant</th><th>Fixtures</th><th>Accuracy</th><th>Brier</th><th>Log loss</th><th>Period</th></tr></thead><tbody>
                {(backtest.models ?? []).map((row) => <tr key={row.model}><td>{row.model}</td><td>{row.n_test}</td><td>{pct(row.accuracy)}</td><td>{row.brier.toFixed(3)}</td><td>{row.log_loss.toFixed(3)}</td><td>{row.period_start.slice(0,10)} – {row.period_end.slice(0,10)}</td></tr>)}
              </tbody></table></div>
              <h3>Paired comparison on common fixtures</h3>
              {(backtest.paired_comparisons ?? []).length ? <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Model A</th><th>Model B</th><th>Common fixtures</th><th>Δ Brier A−B</th><th>Δ Log loss A−B</th><th>Δ Accuracy A−B</th></tr></thead><tbody>
                {(backtest.paired_comparisons ?? []).map((row) => <tr key={row.model_a + row.model_b}><td>{row.model_a}</td><td>{row.model_b}</td><td>{row.n_paired}</td><td>{row.mean_delta_brier_a_minus_b.toFixed(4)}</td><td>{row.mean_delta_log_loss_a_minus_b.toFixed(4)}</td><td>{(row.mean_delta_accuracy_a_minus_b * 100).toFixed(2)} pp</td></tr>)}
              </tbody></table></div> : <p>No common fixtures were available for paired comparisons.</p>}
              <p className="fine">{backtest.method} {backtest.comparison_note}</p>
            </>)}
        </div>
        {data.calibration && <div className="matchPanel">
          <div className="eyebrow">PROBABILITY CALIBRATION</div><h3>Calibration status: diagnostic only</h3>
          <p>{data.calibration.note}</p><small>Minimum engineering gate: {data.calibration.minimum_settled_samples_for_calibrator} settled observations. No calibration transform is currently applied.</small>
        </div>}
        <p className="fine">{data.message} Metrics describe historical sample performance and do not guarantee future outcomes.</p>
      </>}
  </main>;
}
