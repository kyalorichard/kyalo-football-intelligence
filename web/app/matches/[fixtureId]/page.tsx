"use client";

import WorkspaceNav from "@/components/WorkspaceNav";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase";

type RecordData = Record<string, unknown>;
type MatchResponse = { fixture: RecordData; prediction: RecordData | null };

const apiBase = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
const pct = (value: unknown) => {
  if (typeof value !== "number" || !Number.isFinite(value)) return "Not available";
  return `${(value <= 1 ? value * 100 : value).toFixed(1)}%`;
};
const text = (value: unknown, fallback = "Not available") =>
  value === null || value === undefined || value === "" ? fallback : String(value);

function probabilityNumber(value: unknown): number | null {
  if (typeof value !== "number" || !Number.isFinite(value)) return null;
  const percent = value <= 1 ? value * 100 : value;
  return percent >= 0 && percent <= 100 ? percent : null;
}

function OutcomeMetric({ label, value, tone }: { label: string; value: unknown; tone: "home" | "draw" | "away" }) {
  return <div className={`outcomeMetric outcomeMetric-${tone}`}>
    <span>{label}</span><strong>{pct(value)}</strong>
  </div>;
}

export default function MatchDetailPage() {
  const params = useParams<{ fixtureId: string }>();
  const fixtureId = params.fixtureId;
  const [data, setData] = useState<MatchResponse | null>(null);
  const [premiumPrediction, setPremiumPrediction] = useState<RecordData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      const base = apiBase();
      if (!base) { setError("The KFI data API has not been configured."); setLoading(false); return; }
      try {
        const response = await fetch(`${base}/v1/matches/${encodeURIComponent(fixtureId)}`);
        const body = await response.json();
        if (!response.ok) throw new Error(body.detail ?? "Match details are unavailable.");
        if (active) setData(body);
        try {
          const { data: sessionData } = await supabaseBrowser().auth.getSession();
          const token = sessionData.session?.access_token;
          if (token) {
            const premiumResponse = await fetch(`${base}/v1/premium/matches/${encodeURIComponent(fixtureId)}`, {
              headers: { Authorization: `Bearer ${token}` },
            });
            if (premiumResponse.ok) {
              const premiumBody = await premiumResponse.json();
              if (active) setPremiumPrediction(premiumBody.prediction ?? null);
            }
          }
        } catch {
          // Public match information remains available if subscriber authentication is absent.
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load match details.");
      } finally { if (active) setLoading(false); }
    }
    if (fixtureId) void load();
    return () => { active = false; };
  }, [fixtureId]);

  const fixture = data?.fixture ?? {};
  const prediction = data?.prediction;
  const marketRows: [string, unknown][] = prediction ? ([
    ["Over 1.5 goals", prediction.p_over_1_5 ?? prediction.over_1_5],
    ["Over 2.5 goals", prediction.p_over_2_5 ?? prediction.over_2_5],
    ["Under 2.5 goals", prediction.p_under_2_5 ?? prediction.under_2_5],
    ["Over 3.5 goals", prediction.p_over_3_5 ?? prediction.over_3_5],
    ["BTTS — Yes", prediction.p_btts_yes ?? prediction.btts_yes],
    ["BTTS — No", prediction.p_btts_no ?? prediction.btts_no],
    ["Home or Draw", prediction.p_home_or_draw ?? prediction.home_or_draw],
    ["Away or Draw", prediction.p_away_or_draw ?? prediction.away_or_draw],
    ["Home or Away", prediction.p_home_or_away ?? prediction.home_or_away],
    ["Corners Over 8.5", prediction.corners_over_8_5],
    ["Corners Over 9.5", prediction.corners_over_9_5],
    ["Corners Over 10.5", prediction.corners_over_10_5],
    ["Yellow cards Over 2.5", prediction.yellow_over_2_5],
    ["Yellow cards Over 3.5", prediction.yellow_over_3_5],
    ["Yellow cards Over 4.5", prediction.yellow_over_4_5],
  ] as [string, unknown][]).filter(([, value]) => typeof value === "number" && Number.isFinite(value)) : [];
  const homeProbability = prediction?.p_home ?? prediction?.home_win;
  const drawProbability = prediction?.p_draw ?? prediction?.draw;
  const awayProbability = prediction?.p_away ?? prediction?.away_win;
  const homeWidth = probabilityNumber(homeProbability) ?? 0;
  const drawWidth = probabilityNumber(drawProbability) ?? 0;
  const awayWidth = probabilityNumber(awayProbability) ?? 0;

  return <main className="section pageSection matchPage">
    <WorkspaceNav />
    <a className="backLink" href="/fixtures">← Back to fixtures</a>
    {loading ? <div className="empty"><h3>Loading match analysis…</h3></div> :
      error ? <div className="empty"><h3>Match details unavailable</h3><p>{error}</p></div> :
      <>
        <div className="eyebrow">MATCH CENTRE · FIXTURE {text(fixture.fixture_id, fixtureId)}</div>
        <h2>{text(fixture.home_team, "Home")} <span className="versus">vs</span> {text(fixture.away_team, "Away")}</h2>
        <p className="sectionLead">{text(fixture.league ?? fixture.competition, "Competition pending")} · {text(fixture.country, "Country not supplied")} · {text(fixture.date, "Date pending")}{fixture.kickoff_time_local ? ` · ${fixture.kickoff_time_local}` : ""}</p>
        <div className="matchScore">{fixture.home_goals != null && fixture.away_goals != null ? `${fixture.home_goals} – ${fixture.away_goals}` : text(fixture.status, "Schedule pending")}</div>
        {!prediction ? <div className="empty"><h3>No published forecast for this match</h3><p>The fixture is in the catalogue, but KFI has not stored a prediction for it yet.</p></div> :
          <>
            <section className="matchPanel predictionSnapshot" aria-labelledby="prediction-snapshot-title">
              <div className="matchPanelHead predictionSnapshotHead">
                <div><div className="eyebrow">PREDICTION SNAPSHOT</div><h3 id="prediction-snapshot-title">Match outcome probabilities</h3></div>
                <span className="modelVersion">{text(prediction.model_version, "Model version not recorded")}</span>
              </div>
              <div className="outcomeMetrics">
                <OutcomeMetric label="Home win" value={homeProbability} tone="home"/>
                <OutcomeMetric label="Draw" value={drawProbability} tone="draw"/>
                <OutcomeMetric label="Away win" value={awayProbability} tone="away"/>
              </div>
              <div className="probabilityDistribution" role="img" aria-label={`Outcome probability distribution: home ${pct(homeProbability)}, draw ${pct(drawProbability)}, away ${pct(awayProbability)}`}>
                <span className="distributionHome" style={{width:`${homeWidth}%`}}/>
                <span className="distributionDraw" style={{width:`${drawWidth}%`}}/>
                <span className="distributionAway" style={{width:`${awayWidth}%`}}/>
              </div>
              <div className="distributionLegend"><span><i className="legendHome"/>Home</span><span><i className="legendDraw"/>Draw</span><span><i className="legendAway"/>Away</span></div>
              <div className="predictionMetaGrid">
                <div><small>Training matches</small><strong>{text(prediction.history_n, "Not recorded")}</strong></div>
                <div><small>Calibration</small><strong>{text(prediction.calibration_status, "Not recorded")}</strong></div>
                <div><small>Generated</small><strong>{text(prediction.generated_at_utc)}</strong></div>
                {prediction.training_cutoff ? <div><small>Training data cutoff</small><strong>{text(prediction.training_cutoff)}</strong></div> : null}
              </div>
              {prediction.model_status ? <p className="fine">{text(prediction.model_status)}</p> : null}
            </section>
            {premiumPrediction && <div className="matchPanel">
              <div className="eyebrow">SUBSCRIBER ANALYSIS</div><h3>Advanced match markets</h3>
              <div className="marketProbabilityGrid">
                {([
                  ["Over 1.5 goals", premiumPrediction.over_1_5],
                  ["Over 3.5 goals", premiumPrediction.over_3_5],
                  ["Under 2.5 goals", premiumPrediction.under_2_5],
                  ["Under 3.5 goals", premiumPrediction.under_3_5],
                  ["BTTS — No", premiumPrediction.btts_no],
                  ["Home or Draw", premiumPrediction.home_or_draw],
                  ["Away or Draw", premiumPrediction.away_or_draw],
                  ["Home or Away", premiumPrediction.home_or_away],
                  ["Corners Over 8.5", premiumPrediction.corners_over_8_5],
                  ["Corners Over 9.5", premiumPrediction.corners_over_9_5],
                  ["Corners Over 10.5", premiumPrediction.corners_over_10_5],
                  ["Yellow cards Over 2.5", premiumPrediction.yellow_over_2_5],
                  ["Yellow cards Over 3.5", premiumPrediction.yellow_over_3_5],
                  ["Yellow cards Over 4.5", premiumPrediction.yellow_over_4_5],
                ] as [string, unknown][]).filter(([, value]) => typeof value === "number").map(([label, value]) =>
                  <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}
              </div>
              <div className="premiumExtra">
                {premiumPrediction.top_scores ? <p><b>Top scorelines:</b> {String(premiumPrediction.top_scores)}</p> : null}
                {typeof premiumPrediction.expected_corners === "number" ? <span>Expected corners: {premiumPrediction.expected_corners.toFixed(2)}</span> : null}
                {typeof premiumPrediction.expected_yellow_cards === "number" ? <span>Expected yellow cards: {premiumPrediction.expected_yellow_cards.toFixed(2)}</span> : null}
                {typeof premiumPrediction.expected_red_cards === "number" ? <span>Expected red cards: {premiumPrediction.expected_red_cards.toFixed(2)}</span> : null}
              </div>
            </div>}
            <section className="matchPanel additionalMarkets">
              <div className="eyebrow">OTHER AVAILABLE MARKETS</div><h3>Additional probabilities</h3>
              {marketRows.length ? <div className="marketProbabilityGrid">{marketRows.map(([label, value]) =>
                <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}</div> :
                <p className="sectionLead">No additional market probabilities were stored for this forecast.</p>}
              {prediction.top_scores ? <p className="topScores"><b>Most likely scorelines:</b> {text(prediction.top_scores)}</p> : null}
            </section>
          </>
        }
        <p className="fine">Probabilities are statistical estimates, not guarantees. Some markets may be unavailable where the underlying match statistics are insufficient. Detailed scoreline, double-chance, corners and cards analysis is available to authenticated subscribers with an active membership. Visit the <a className="matchLink" href="/premium/predictions">advanced prediction centre</a> for the full forecast catalogue.</p>
      </>}
  </main>;
}
