"use client";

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

function Metric({ label, value }: { label: string; value: unknown }) {
  return <div className="matchMetric"><small>{label}</small><strong>{pct(value)}</strong></div>;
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
    ["Home win", prediction.p_home ?? prediction.home_win],
    ["Draw", prediction.p_draw ?? prediction.draw],
    ["Away win", prediction.p_away ?? prediction.away_win],
    ["Over 1.5 goals", prediction.over_1_5],
    ["Over 2.5 goals", prediction.p_over_2_5 ?? prediction.over_2_5],
    ["Under 2.5 goals", prediction.under_2_5],
    ["Over 3.5 goals", prediction.over_3_5],
    ["BTTS — Yes", prediction.p_btts_yes ?? prediction.btts_yes],
    ["BTTS — No", prediction.btts_no],
    ["Home or Draw", prediction.home_or_draw],
    ["Away or Draw", prediction.away_or_draw],
    ["Home or Away", prediction.home_or_away],
    ["Corners Over 8.5", prediction.corners_over_8_5],
    ["Corners Over 9.5", prediction.corners_over_9_5],
    ["Corners Over 10.5", prediction.corners_over_10_5],
    ["Yellow cards Over 2.5", prediction.yellow_over_2_5],
    ["Yellow cards Over 3.5", prediction.yellow_over_3_5],
    ["Yellow cards Over 4.5", prediction.yellow_over_4_5],
  ] as [string, unknown][]).filter(([, value]) => typeof value === "number") : [];

  return <main className="section pageSection matchPage">
    <nav className="workspaceNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/performance">Performance</a><a href="/coverage">Coverage</a><a href="/premium/predictions">Advanced</a><a href="/dashboard">Dashboard</a></div></nav>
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
            <div className="matchPanel">
              <div className="matchPanelHead"><div><div className="eyebrow">PREDICTION SNAPSHOT</div><h3>Probability breakdown</h3></div><span>{text(prediction.model_version, "Model version not recorded")}</span></div>
              <div className="matchMetrics">
                <Metric label="Home win" value={prediction.p_home ?? prediction.home_win}/>
                <Metric label="Draw" value={prediction.p_draw ?? prediction.draw}/>
                <Metric label="Away win" value={prediction.p_away ?? prediction.away_win}/>
              </div>
              <p className="fine">Generated: {text(prediction.generated_at_utc)} · Training history: {text(prediction.history_n)}</p>
            </div>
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
            <div className="matchPanel">
              <div className="eyebrow">AVAILABLE MARKETS</div><h3>Market probabilities</h3>
              {marketRows.length ? <div className="marketProbabilityGrid">{marketRows.map(([label, value]) =>
                <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}</div> :
                <p className="sectionLead">No additional market probabilities were stored for this forecast.</p>}
              {prediction.top_scores ? <p className="topScores"><b>Most likely scorelines:</b> {text(prediction.top_scores)}</p> : null}
              {prediction.model_status ? <p className="fine">{text(prediction.model_status)}</p> : null}
            </div>
          </>
        }
        <p className="fine">Probabilities are statistical estimates, not guarantees. Some markets may be unavailable where the underlying match statistics are insufficient. Detailed scoreline, double-chance, corners and cards analysis is available to authenticated subscribers with an active membership. Visit the <a className="matchLink" href="/premium/predictions">advanced prediction centre</a> for the full forecast catalogue.</p>
      </>}
  </main>;
}
