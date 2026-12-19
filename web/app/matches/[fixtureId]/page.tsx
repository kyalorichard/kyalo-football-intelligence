"use client";

import WorkspaceNav from "@/components/WorkspaceNav";

import { useEffect, useState } from "react";
import { useParams } from "next/navigation";
import { supabaseBrowser } from "@/lib/supabase";

type RecordData = Record<string, unknown>;
type MatchResponse = { fixture: RecordData; prediction: RecordData | null; historical_intelligence?: RecordData | null; match_statistics?: RecordData[] };
type MatchAIResponse = { status: string; items: RecordData[]; count: number; note?: string };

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
  const [matchAI, setMatchAI] = useState<MatchAIResponse | null>(null);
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
          const intelligenceResponse = await fetch(`${base}/v1/matches/${encodeURIComponent(fixtureId)}/intelligence`);
          if (intelligenceResponse.ok) {
            const intelligenceBody = await intelligenceResponse.json();
            if (active) setMatchAI(intelligenceBody);
          }
        } catch {
          // Optional AI evidence must not block the base Match Centre.
        }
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
  const historical = data?.historical_intelligence ?? null;
  const matchStatistics = Array.isArray(data?.match_statistics) ? data.match_statistics : [];
  const statisticLabels: Record<string, string> = {
    shots: "Shots", shots_on_target: "Shots on target", shots_off_target: "Shots off target",
    corners: "Corners", fouls: "Fouls", yellow_cards: "Yellow cards",
    red_cards: "Red cards", offsides: "Offsides", possession: "Possession",
    saves: "Saves", passes: "Passes", pass_accuracy: "Pass accuracy",
  };
  const statisticKeys = Object.keys(statisticLabels).filter(key =>
    matchStatistics.some(row => row[key] !== null && row[key] !== undefined)
  );
  const historicalHome = historical?.home_team as RecordData | undefined;
  const historicalAway = historical?.away_team as RecordData | undefined;
  const headToHead = historical?.head_to_head as RecordData | undefined;
  const formWindows = [5, 10, 15];
  const formMetric = (team: RecordData | undefined, window: number, key: string) => {
    const form = team?.form as Record<string, RecordData> | undefined;
    const sample = form?.[String(window)];
    return sample?.[key] ?? "—";
  };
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
  const teamStrengthEvidence = prediction?.team_strength_evidence &&
    typeof prediction.team_strength_evidence === "object"
      ? prediction.team_strength_evidence as RecordData : null;
  const teamStrengthValues = teamStrengthEvidence?.values &&
    typeof teamStrengthEvidence.values === "object"
      ? teamStrengthEvidence.values as RecordData : null;
  const probabilityUncertainty = prediction?.probability_uncertainty &&
    typeof prediction.probability_uncertainty === "object"
      ? prediction.probability_uncertainty as RecordData : null;
  const homeProbability = prediction?.p_home ?? prediction?.home_win;
  const drawProbability = prediction?.p_draw ?? prediction?.draw;
  const awayProbability = prediction?.p_away ?? prediction?.away_win;
  const homeWidth = probabilityNumber(homeProbability) ?? 0;
  const drawWidth = probabilityNumber(drawProbability) ?? 0;
  const awayWidth = probabilityNumber(awayProbability) ?? 0;
  const groupedMarkets = [
    { title: "Goals", rows: marketRows.filter(([label]) => /goals/i.test(label)) },
    { title: "Both teams to score", rows: marketRows.filter(([label]) => /BTTS/i.test(label)) },
    { title: "Double chance", rows: marketRows.filter(([label]) => /Home or Draw|Away or Draw|Home or Away/i.test(label)) },
    { title: "Corners", rows: marketRows.filter(([label]) => /Corners/i.test(label)) },
    { title: "Cards", rows: marketRows.filter(([label]) => /cards/i.test(label)) },
  ].filter((group) => group.rows.length > 0);
  const scoreCandidates = Array.isArray(prediction?.top_score_candidates)
    ? (prediction.top_score_candidates as Array<Record<string, unknown>>).slice(0, 5)
    : [];
  const homeXg = typeof prediction?.home_xg_model === "number" ? prediction.home_xg_model : null;
  const awayXg = typeof prediction?.away_xg_model === "number" ? prediction.away_xg_model : null;
  const premiumHomeXg = typeof premiumPrediction?.home_xg_model === "number" ? premiumPrediction.home_xg_model : homeXg;
  const premiumAwayXg = typeof premiumPrediction?.away_xg_model === "number" ? premiumPrediction.away_xg_model : awayXg;
  const hasXg = premiumHomeXg !== null || premiumAwayXg !== null;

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
        {historical ? <section className="matchPanel historicalIntelligence">
          <div className="eyebrow">HISTORICAL TEAM INTELLIGENCE</div>
          <h3>Recent form and matchup context</h3>
          <p className="fine">{text(historical.source_matches, "0")} completed matches available · {text(historical.season, "Season not identified")} · pre-kickoff results only</p>
          <div className="historicalTeamGrid">
            {([{ team: historicalHome, label: fixture.home_team, side: "Home team" }, { team: historicalAway, label: fixture.away_team, side: "Away team" }] as Array<{team: RecordData | undefined; label: unknown; side: string}>).map(({team, label, side}) =>
              <div className="historicalTeamCard" key={side}>
                <div className="eyebrow">{side}</div><h4>{text(label)}</h4>
                <div className="historicalFormTable">
                  <div className="historicalFormRow historicalFormHeader"><span>Window</span><span>W-D-L</span><span>Pts/Match</span><span>GF–GA</span></div>
                  {formWindows.map((window) => <div className="historicalFormRow" key={window}>
                    <span>Last {window}</span>
                    <strong>{text(formMetric(team, window, "wins"))}-{text(formMetric(team, window, "draws"))}-{text(formMetric(team, window, "losses"))}</strong>
                    <strong>{text(formMetric(team, window, "points_per_match"))}</strong>
                    <strong>{text(formMetric(team, window, "goals_for"))}–{text(formMetric(team, window, "goals_against"))}</strong>
                  </div>)}
                </div>
                <div className="historicalVenueGrid">
                  {(["home_form", "away_form"] as const).map((venue) => {
                    const sample = team?.[venue] as RecordData | undefined;
                    return <div key={venue}><small>{venue === "home_form" ? "At home" : "Away"}</small>
                      <strong>{text(sample?.points_per_match, "—")} PPM</strong>
                      <span>{text(sample?.matches, "0")} matches · {text(sample?.goals_for, "0")}–{text(sample?.goals_against, "0")} goals</span>
                    </div>;
                  })}
                </div>
                <p className="fine">League position: {text(team?.league_position, "Not available")}</p>
              </div>)}
          </div>
          {headToHead ? <div className="historicalH2h">
            <h4>Head-to-head · latest 10 meetings</h4>
            <p className="fine">Scope: {text(historical.head_to_head_scope, "available competition history")} · {text(headToHead.matches_available, "0")} prior meetings.</p>
            <p className="fine">Scope: {text(historical.head_to_head_scope, "available competition history")} · {text(headToHead.matches_available, "0")} prior meetings.</p>
            <div className="historicalH2hMetrics">
              <div><small>{text(fixture.home_team, "Home")} wins</small><strong>{text(headToHead.home_team_wins, "0")}</strong></div>
              <div><small>Draws</small><strong>{text(headToHead.draws, "0")}</strong></div>
              <div><small>{text(fixture.away_team, "Away")} wins</small><strong>{text(headToHead.away_team_wins, "0")}</strong></div>
              <div><small>Meetings available</small><strong>{text(headToHead.matches_available, "0")}</strong></div>
            </div>
          </div> : null}
          {Array.isArray(historical.data_limitations) && historical.data_limitations.length > 0 ?
            <p className="fine">{(historical.data_limitations as unknown[]).map(String).join(" ")}</p> : null}
        </section> : null}
        {matchAI && matchAI.items.length > 0 ? <section className="matchPanel">
          <div className="eyebrow">SOURCE-LINKED TEAM NEWS</div>
          <h3>Evidence-based match context</h3>
          <p className="fine">AI-extracted summaries from configured public feeds. These are unverified source reports, not confirmed team news, and do not alter the statistical forecast.</p>
          <div className="matchAIEvents">
            {matchAI.items.map((item, index) => <article className="marketProbability" key={String(item.evidence_key ?? index)}>
              <span>{text(item.event_type, "Team update").replaceAll("_", " ")} · {text(item.team)}</span>
              <strong>{text(item.person, "No person identified")}</strong>
              <p>{text(item.evidence)}</p>
              <small>{item.effective_date ? `Effective date: ${String(item.effective_date)} · ` : ""}{item.published_at_utc ? `Published: ${String(item.published_at_utc)} · ` : item.published_at_source ? `Source publication time: ${String(item.published_at_source)} · ` : "Publication time not supplied · "}{item.retrieved_at_utc ? `Retrieved: ${String(item.retrieved_at_utc)}` : "Retrieval time not recorded"}</small>
              {typeof item.source_url === "string" && item.source_url.startsWith("https://") ? <p><a className="matchLink" href={item.source_url} target="_blank" rel="noopener noreferrer">Open source evidence ↗</a></p> : <small>Source link unavailable</small>}
            </article>)}
          </div>
        </section> : null}
        {matchStatistics.length > 0 && statisticKeys.length > 0 ? <section className="matchPanel">
          <div className="eyebrow">MATCH STATISTICS</div><h3>Recorded match performance</h3>
          <p className="fine">Statistics are shown only when the provider supplied observed values; missing metrics are not estimated.</p>
          <div className="marketProbabilityGrid">
            {statisticKeys.map(key => <div className="marketProbability" key={key}>
              <span>{statisticLabels[key]}</span>
              <strong>{String(matchStatistics[0]?.[key] ?? "—")} <span className="versus">–</span> {String(matchStatistics[1]?.[key] ?? "—")}</strong>
            </div>)}
          </div>
        </section> : null}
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
              {teamStrengthEvidence?.status === "available" && teamStrengthValues ? <div className="modelDataLimits">
                <div><strong>Point-in-time team strength evidence</strong>
                  <span>Home Elo: {text(teamStrengthValues.home_elo)} · Away Elo: {text(teamStrengthValues.away_elo)} · Elo difference: {text(teamStrengthValues.elo_difference)}. Recent form (points per match): {text(teamStrengthValues.home_form_points_per_match_last5)} vs {text(teamStrengthValues.away_form_points_per_match_last5)}. Snapshot version {text(teamStrengthEvidence.feature_set_version)} · {text(teamStrengthEvidence.source_count, "0")} source references · cutoff {text(teamStrengthEvidence.as_of)}. These are pre-match inputs, not calibrated feature attributions.</span>
                </div>
              </div> : teamStrengthEvidence?.status === "unavailable" ? <p className="fine">Point-in-time team-strength evidence is not available for this forecast.</p> : null}
              {probabilityUncertainty ? <div className="modelDataLimits">
                <div><strong>Probability distribution uncertainty: {text(probabilityUncertainty.level, "Not recorded")}</strong>
                  <span>Normalized entropy: {typeof probabilityUncertainty.normalized_entropy === "number" ? `${(probabilityUncertainty.normalized_entropy * 100).toFixed(1)}%` : "—"} · Top-outcome probability gap: {typeof probabilityUncertainty.top_two_probability_gap === "number" ? `${(probabilityUncertainty.top_two_probability_gap * 100).toFixed(1)} percentage points` : "—"}. This describes probability dispersion, not a confidence interval or calibrated certainty.</span>
                </div>
              </div> : null}
              <div className="predictionMetaGrid">
                <div><small>Training matches</small><strong>{text(prediction.history_n, "Not recorded")}</strong></div>
                <div><small>Calibration</small><strong>{text(prediction.calibration_status, "Not recorded")}</strong></div>
                <div><small>Generated</small><strong>{text(prediction.generated_at_utc)}</strong></div>
                {prediction.training_cutoff ? <div><small>Training data cutoff</small><strong>{text(prediction.training_cutoff)}</strong></div> : null}
              </div>
              {prediction.model_status ? <p className="fine">{text(prediction.model_status)}</p> : null}
            </section>
            {premiumPrediction && <section className="matchPanel advancedAnalysis">
              <div className="eyebrow">SUBSCRIBER ANALYSIS</div><h3>Advanced match analysis</h3>
              {hasXg && <div className="xgPanel">
                <div><small>Expected goals · Home</small><strong>{premiumHomeXg === null ? "—" : premiumHomeXg.toFixed(2)}</strong><span>{text(fixture.home_team, "Home")}</span></div>
                <div><small>Expected goals · Away</small><strong>{premiumAwayXg === null ? "—" : premiumAwayXg.toFixed(2)}</strong><span>{text(fixture.away_team, "Away")}</span></div>
              </div>}
              {scoreCandidates.length > 0 ? <div className="scorelineSection">
                <h4>Most likely correct scores</h4>
                <div className="scorelineGrid">{scoreCandidates.map((item, index) => <div className="scorelineCard" key={String(item.score ?? index)}>
                  <strong>{text(item.score, "Score unavailable")}</strong><span>{pct(item.probability)}</span>
                </div>)}</div>
              </div> : premiumPrediction.top_scores ? <div className="scorelineSection"><h4>Most likely scorelines</h4><p>{String(premiumPrediction.top_scores)}</p></div> : null}
              <div className="advancedMarketGroup">
                <h4>Goals and double chance</h4>
                <div className="marketProbabilityGrid">
                  {([
                    ["Over 1.5 goals", premiumPrediction.p_over_1_5 ?? premiumPrediction.over_1_5],
                    ["Over 3.5 goals", premiumPrediction.p_over_3_5 ?? premiumPrediction.over_3_5],
                    ["Under 2.5 goals", premiumPrediction.p_under_2_5 ?? premiumPrediction.under_2_5],
                    ["Under 3.5 goals", premiumPrediction.p_under_3_5 ?? premiumPrediction.under_3_5],
                    ["BTTS — No", premiumPrediction.p_btts_no ?? premiumPrediction.btts_no],
                    ["Home or Draw", premiumPrediction.p_home_or_draw ?? premiumPrediction.home_or_draw],
                    ["Away or Draw", premiumPrediction.p_away_or_draw ?? premiumPrediction.away_or_draw],
                    ["Home or Away", premiumPrediction.p_home_or_away ?? premiumPrediction.home_or_away],
                  ] as [string, unknown][]).filter(([, value]) => typeof value === "number" && Number.isFinite(value)).map(([label, value]) =>
                    <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}
                </div>
              </div>
              <div className="premiumExtra">
                {typeof premiumPrediction.expected_corners === "number" ? <span>Expected corners: {premiumPrediction.expected_corners.toFixed(2)}</span> : null}
                {typeof premiumPrediction.expected_yellow_cards === "number" ? <span>Expected yellow cards: {premiumPrediction.expected_yellow_cards.toFixed(2)}</span> : null}
                {typeof premiumPrediction.expected_red_cards === "number" ? <span>Expected red cards: {premiumPrediction.expected_red_cards.toFixed(2)}</span> : null}
              </div>
              <div className="advancedMarketGroup">
                <h4>Additional event probabilities</h4>
                <div className="marketProbabilityGrid">
                  {([
                    ["Corners Over 8.5", premiumPrediction.corners_over_8_5],
                    ["Corners Over 9.5", premiumPrediction.corners_over_9_5],
                    ["Corners Over 10.5", premiumPrediction.corners_over_10_5],
                    ["Yellow cards Over 2.5", premiumPrediction.yellow_over_2_5],
                    ["Yellow cards Over 3.5", premiumPrediction.yellow_over_3_5],
                    ["Yellow cards Over 4.5", premiumPrediction.yellow_over_4_5],
                  ] as [string, unknown][]).filter(([, value]) => typeof value === "number" && Number.isFinite(value)).map(([label, value]) =>
                    <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}
                </div>
              </div>
            </section>}
            <section className="matchPanel additionalMarkets">
              <div className="eyebrow">OTHER AVAILABLE MARKETS</div><h3>Additional probabilities</h3>
              {groupedMarkets.length ? groupedMarkets.map((group) => <div className="advancedMarketGroup" key={group.title}>
                <h4>{group.title}</h4>
                <div className="marketProbabilityGrid">{group.rows.map(([label, value]) =>
                  <div className="marketProbability" key={label}><span>{label}</span><strong>{pct(value)}</strong></div>)}</div>
              </div>) : <p className="sectionLead">No additional market probabilities were stored for this forecast.</p>}
              {scoreCandidates.length > 0 ? <div className="scorelineSection">
                <h4>Most likely correct scores</h4>
                <div className="scorelineGrid">{scoreCandidates.map((item, index) => <div className="scorelineCard" key={String(item.score ?? index)}>
                  <strong>{text(item.score, "Score unavailable")}</strong><span>{pct(item.probability)}</span>
                </div>)}</div>
              </div> : prediction.top_scores ? <p className="topScores"><b>Most likely scorelines:</b> {text(prediction.top_scores)}</p> : null}
              {(homeXg !== null || awayXg !== null) && <div className="xgPanel">
                <div><small>Expected goals · Home</small><strong>{homeXg === null ? "—" : homeXg.toFixed(2)}</strong></div>
                <div><small>Expected goals · Away</small><strong>{awayXg === null ? "—" : awayXg.toFixed(2)}</strong></div>
              </div>}
              <p className="fine">Only markets returned by the prediction service are shown. Missing values are not treated as zero.</p>
            </section>
            <section className="matchPanel modelContextPanel">
              <div className="eyebrow">PREDICTION INTELLIGENCE</div><h3>Why the model produces this forecast</h3>
              <p>The current KFI baseline estimates team scoring rates from historical results, applies recency weighting and opponent-strength adjustments, then converts a scoreline probability matrix into the displayed markets.</p>
              <div className="explanationSignalGrid">
                <div><span className="signalIcon">01</span><strong>Recent historical results</strong><p>Older matches receive less weight than more recent matches. This helps the model respond gradually to changing team performance.</p></div>
                <div><span className="signalIcon">02</span><strong>Attack and defence strength</strong><p>Scoring and conceding rates are estimated for each team and adjusted against the opponent's corresponding strength.</p></div>
                {String(prediction.model_family ?? "").includes("Elo") ? <div><span className="signalIcon">03</span><strong>Elo strength adjustment</strong><p>Historical results update team ratings. The rating difference modifies the expected scoring rates.</p></div> : null}
                {typeof prediction.dixon_coles_rho === "number" && prediction.dixon_coles_rho !== 0 ? <div><span className="signalIcon">04</span><strong>Low-score correction</strong><p>The Dixon–Coles adjustment modifies selected low-scoring scoreline probabilities before market probabilities are aggregated.</p></div> : null}
                <div><span className="signalIcon">05</span><strong>Scoreline probability model</strong><p>Home and away goal distributions are combined to derive 1X2, goals, BTTS and correct-score probabilities.</p></div>
              </div>
              {(premiumHomeXg !== null || premiumAwayXg !== null) && <div className="modelEdgeNote">
                <small>Expected-goals comparison</small>
                <strong>{premiumHomeXg !== null && premiumAwayXg !== null ? premiumHomeXg > premiumAwayXg ? `${text(fixture.home_team, "Home")} has the higher modelled goal expectation` : premiumAwayXg > premiumHomeXg ? `${text(fixture.away_team, "Away")} has the higher modelled goal expectation` : "Both teams have equal modelled goal expectations" : "Expected-goals comparison is incomplete"}</strong>
                <span>Difference: {premiumHomeXg !== null && premiumAwayXg !== null ? Math.abs(premiumHomeXg - premiumAwayXg).toFixed(2) : "Not available"} goals. This is a model output, not a guarantee of match dominance.</span>
              </div>}
              <div className="modelDataLimits">
                <div><strong>Historical evidence and limitations</strong><span>Form, venue splits, standings and head-to-head summaries are derived from completed scorelines in the available competition history. They are descriptive indicators and are not calibrated feature attributions.</span></div>
              </div>
              <div className="modelContextGrid">
                <div><small>Model version</small><strong>{text(prediction.model_version, "Not recorded")}</strong></div>
                <div><small>Model family</small><strong>{text(prediction.model_family, "Not recorded")}</strong></div>
                <div><small>Historical training sample</small><strong>{text(prediction.history_n, "Not recorded")} matches</strong></div>
                <div><small>Calibration status</small><strong>{text(prediction.calibration_status, "Not recorded")}</strong></div>
                <div><small>Training data cutoff</small><strong>{text(prediction.training_cutoff, "Not recorded")}</strong></div>
                {typeof prediction.dixon_coles_rho === "number" ? <div><small>Dixon–Coles parameter</small><strong>{prediction.dixon_coles_rho.toFixed(3)}</strong></div> : null}
              </div>
              <p className="fine">This is a model-method explanation, not a feature-attribution or causal analysis. Current calibration status is {text(prediction.calibration_status, "not recorded")}; a larger outcome probability is not, by itself, evidence of a reliable forecast.</p>
              <a className="matchLink" href="/performance">Review historical model performance →</a>
            </section>
          </>
        }
        <p className="fine">Probabilities are statistical estimates, not guarantees. Some markets may be unavailable where the underlying match statistics are insufficient. Detailed scoreline, double-chance, corners and cards analysis is available to authenticated subscribers with an active membership. Visit the <a className="matchLink" href="/premium/predictions">advanced prediction centre</a> for the full forecast catalogue.</p>
      </>}
  </main>;
}
