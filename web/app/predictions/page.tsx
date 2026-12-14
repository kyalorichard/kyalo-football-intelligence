"use client";

import WorkspaceNav from "@/components/WorkspaceNav";
import { useEffect, useMemo, useState } from "react";
import AdSlot from "@/components/AdSlot";

type Prediction = {
  prediction_id?: string;
  fixture_id?: string | number;
  home_team?: string;
  away_team?: string;
  competition?: string;
  country?: string;
  fixture_date?: string;
  prediction_1x2?: string;
  generated_at_utc?: string;
  model_status?: string;
  history_n?: number;
  market_availability?: Record<string, boolean>;
  p_home?: number;
  p_draw?: number;
  p_away?: number;
  p_over_1_5?: number;
  p_over_2_5?: number;
  p_over_3_5?: number;
  p_under_2_5?: number;
  p_btts_yes?: number;
  p_btts_no?: number;
  p_home_or_draw?: number;
  p_away_or_draw?: number;
  p_home_or_away?: number;
  top_score?: string;
  top_score_candidates?: Array<{ score?: string; probability?: number }>;
  expected_corners?: number;
  corners_over_9_5?: number;
  expected_yellow_cards?: number;
  expected_red_cards?: number;
  yellow_over_2_5?: number;
};

type Market = "all" | "home" | "draw" | "away" | "over_1_5" | "over_2_5" | "under_2_5" | "over_3_5" | "btts_yes" | "btts_no" | "double_chance_1x" | "double_chance_x2" | "double_chance_12" | "correct_score" | "corners" | "cards";

function probability(value?: number) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const pct = value <= 1 ? value * 100 : value;
  return `${pct.toFixed(1)}%`;
}

function marketAvailable(p: Prediction, market: Market) {
  if (market === "all" || market === "home" || market === "draw" || market === "away") return true;
  const declared = p.market_availability;
  if (market.startsWith("double_chance")) return declared?.double_chance !== false && typeof p[market === "double_chance_1x" ? "p_home_or_draw" : market === "double_chance_x2" ? "p_away_or_draw" : "p_home_or_away"] === "number";
  if (market === "correct_score") return declared?.correct_score !== false && Boolean(p.top_score);
  if (market === "corners") return declared?.corners === true && (typeof p.expected_corners === "number" || typeof p.corners_over_9_5 === "number");
  if (market === "cards") return (declared?.yellow_cards === true || declared?.red_cards === true) &&
    (typeof p.expected_yellow_cards === "number" || typeof p.expected_red_cards === "number");
  if (market === "btts_yes" || market === "btts_no") return declared?.btts !== false && typeof p[market === "btts_yes" ? "p_btts_yes" : "p_btts_no"] === "number";
  const key = market === "over_1_5" ? "p_over_1_5" : market === "over_2_5" ? "p_over_2_5" : market === "under_2_5" ? "p_under_2_5" : "p_over_3_5";
  return declared?.goals !== false && typeof p[key] === "number";
}

function marketPick(p: Prediction, market: Market) {
  if (market === "home") return probability(p.p_home);
  if (market === "draw") return probability(p.p_draw);
  if (market === "away") return probability(p.p_away);
  if (market === "over_1_5") return probability(p.p_over_1_5);
  if (market === "over_2_5") return probability(p.p_over_2_5);
  if (market === "under_2_5") return probability(p.p_under_2_5);
  if (market === "over_3_5") return probability(p.p_over_3_5);
  if (market === "btts_yes") return probability(p.p_btts_yes);
  if (market === "btts_no") return probability(p.p_btts_no);
  if (market === "double_chance_1x") return probability(p.p_home_or_draw);
  if (market === "double_chance_x2") return probability(p.p_away_or_draw);
  if (market === "double_chance_12") return probability(p.p_home_or_away);
  if (market === "correct_score") return p.top_score ?? "Unavailable";
  if (market === "corners") return typeof p.expected_corners === "number" ? `Expected ${p.expected_corners.toFixed(1)} corners · O9.5 ${probability(p.corners_over_9_5)}` : "Unavailable — insufficient event data";
  if (market === "cards") return typeof p.expected_yellow_cards === "number" || typeof p.expected_red_cards === "number"
    ? `Yellow ${p.expected_yellow_cards?.toFixed(1) ?? "—"} · Red ${p.expected_red_cards?.toFixed(1) ?? "—"}`
    : "Unavailable — insufficient event data";
  return p.prediction_1x2 ?? "Analysis pending";
}

export default function PredictionsPage() {
  const [items, setItems] = useState<Prediction[]>([]);
  const [market, setMarket] = useState<Market>("all");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      setLoading(true);
      setError("");
      const base = process.env.NEXT_PUBLIC_KFI_API_URL;
      if (!base) {
        setError("The KFI data API has not been configured yet.");
        setLoading(false);
        return;
      }
      try {
        const response = await fetch(`${base.replace(/\/$/, "")}/v1/predictions?limit=100`, { cache: "no-store" });
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail ?? "The prediction feed is temporarily unavailable.");
        if (active) setItems(Array.isArray(data.items) ? data.items : []);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load predictions.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return items.filter((prediction) => {
      const text = [prediction.home_team, prediction.away_team, prediction.competition, prediction.country]
        .filter(Boolean).join(" ").toLowerCase();
      if (term && !text.includes(term)) return false;
      return marketAvailable(prediction, market);
    });
  }, [items, market, query]);

  return <main className="section pageSection">
    <WorkspaceNav />
    <div className="eyebrow">MATCH INTELLIGENCE</div>
    <h2>Latest predictions</h2>
    <p className="sectionLead">Explore published probability forecasts across 1X2, goals, BTTS, double chance, correct score and supported event markets. Markets without sufficient source evidence are explicitly unavailable.</p>
    <div className="predictionFilters">
      <input aria-label="Search teams or competitions" value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search team or competition…" />
      <select aria-label="Prediction market" value={market} onChange={(event) => setMarket(event.target.value as Market)}>
        <option value="all">All available markets</option>
        <option value="home">Home win</option><option value="draw">Draw</option><option value="away">Away win</option>
        <option value="over_1_5">Over 1.5 goals</option><option value="over_2_5">Over 2.5 goals</option>
        <option value="under_2_5">Under 2.5 goals</option><option value="over_3_5">Over 3.5 goals</option>
        <option value="btts_yes">Both teams to score — Yes</option><option value="btts_no">Both teams to score — No</option>
        <option value="double_chance_1x">Double chance — Home or Draw</option>
        <option value="double_chance_x2">Double chance — Draw or Away</option>
        <option value="double_chance_12">Double chance — Home or Away</option>
        <option value="correct_score">Correct score</option><option value="corners">Corners (supported data only)</option>
        <option value="cards">Cards (supported data only)</option>
      </select>
    </div>
    <AdSlot placement="predictions" />
    <div className="predictionCount">{filtered.length.toLocaleString()} matches · {items.length.toLocaleString()} published forecasts loaded</div>
    {loading ? <div className="empty"><h3>Loading match intelligence…</h3><p>Connecting to the KFI prediction feed.</p></div> :
      error ? <div className="empty"><h3>Prediction feed unavailable</h3><p>{error}</p><p>The internal Streamlit analytics application remains separate.</p></div> :
      filtered.length === 0 ? <div className="empty"><h3>No matching predictions</h3><p>Try another team, competition or prediction market.</p></div> :
      <div className="predictionList">{filtered.map((prediction, index) => {
        const availability = prediction.market_availability ?? {};
        const summaries = [
          ["Over 2.5 goals", probability(prediction.p_over_2_5)],
          ["BTTS — Yes", probability(prediction.p_btts_yes)],
          ["Double chance 1X", probability(prediction.p_home_or_draw)],
          ["Correct score", prediction.top_score ?? "Not available"],
          ["Corners", availability.corners ? marketPick(prediction, "corners") : "Unavailable"],
          ["Cards", availability.yellow_cards || availability.red_cards ? marketPick(prediction, "cards") : "Unavailable"],
        ];
        const scoreCandidates = prediction.top_score_candidates?.slice(0, 3) ?? [];
        return <article className="prediction" key={prediction.prediction_id ?? prediction.fixture_id ?? index}>
          <div className="predictionFixture">
            <small>{prediction.country ? `${prediction.country} · ` : ""}{prediction.competition ?? "Football"} · {prediction.fixture_date ?? "Fixture date pending"}</small>
            <h3>{prediction.home_team ?? "Home"} <span>vs</span> {prediction.away_team ?? "Away"}</h3>
            <div className="probabilityRow">
              <span>Home <b>{probability(prediction.p_home)}</b></span>
              <span>Draw <b>{probability(prediction.p_draw)}</b></span>
              <span>Away <b>{probability(prediction.p_away)}</b></span>
            </div>
            {market === "all" && <div className="predictionMarkets">
              {summaries.map(([label, value]) => <div key={label}><small>{label}</small><strong>{value}</strong></div>)}
            </div>}
            {market === "correct_score" && scoreCandidates.length > 0 && <div className="predictionScoreCandidates">
              <small>Other leading scorelines</small>{scoreCandidates.map((candidate, candidateIndex) => <span key={candidate.score ?? candidateIndex}>{candidate.score ?? "—"} · {probability(candidate.probability)}</span>)}
            </div>}
          </div>
          <div className="predictionPick"><small>{market === "all" ? "1X2 outlook" : "Selected market"}</small>
            <strong>{market === "all" ? prediction.prediction_1x2 ?? "Analysis pending" : marketAvailable(prediction, market) ? marketPick(prediction, market) : "Unavailable — insufficient source evidence"}</strong>
            {market === "all" && <small>Over 2.5: {probability(prediction.p_over_2_5)} · BTTS: {probability(prediction.p_btts_yes)}</small>}
            {prediction.fixture_id != null && <a className="matchLink" href={`/matches/${encodeURIComponent(String(prediction.fixture_id))}`}>View match analysis →</a>}
          </div>
          {prediction.model_status && <p className="fine">{prediction.model_status}{typeof prediction.history_n === "number" ? ` · ${prediction.history_n} prior competition matches` : ""}</p>}
        </article>;
      })}</div>}
    <p className="fine">Predictions are statistical estimates, not guarantees. Review source coverage, model status and market availability before relying on any forecast. Corners and cards are displayed only when validated event data supports them.</p>
  </main>;
}
