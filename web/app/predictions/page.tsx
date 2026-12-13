"use client";

import { useEffect, useMemo, useState } from "react";
import AdSlot from "@/components/AdSlot";

type Prediction = {
  prediction_id?: string;
  fixture_id?: string | number;
  home_team?: string;
  away_team?: string;
  competition?: string;
  fixture_date?: string;
  prediction_1x2?: string;
  generated_at_utc?: string;
  model_status?: string;
  history_n?: number;
  p_home?: number;
  p_draw?: number;
  p_away?: number;
  p_over_2_5?: number;
  p_btts_yes?: number;
};

type Market = "all" | "home" | "draw" | "away" | "over" | "btts";

function probability(value?: number) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  const pct = value <= 1 ? value * 100 : value;
  return `${pct.toFixed(1)}%`;
}

function marketPick(p: Prediction, market: Market) {
  if (market === "home") return probability(p.p_home);
  if (market === "draw") return probability(p.p_draw);
  if (market === "away") return probability(p.p_away);
  if (market === "over") return probability(p.p_over_2_5);
  if (market === "btts") return probability(p.p_btts_yes);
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
        const response = await fetch(`${base.replace(/\/$/, "")}/v1/predictions?limit=100`);
        if (!response.ok) throw new Error("The prediction feed is temporarily unavailable.");
        const data = await response.json();
        if (active) setItems(Array.isArray(data.items) ? data.items : []);
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Could not load predictions.");
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => {
    const term = query.trim().toLowerCase();
    return items.filter((p) => {
      const text = [p.home_team, p.away_team, p.competition].filter(Boolean).join(" ").toLowerCase();
      if (term && !text.includes(term)) return false;
      if (market === "home") return p.p_home !== undefined;
      if (market === "draw") return p.p_draw !== undefined;
      if (market === "away") return p.p_away !== undefined;
      if (market === "over") return p.p_over_2_5 !== undefined;
      if (market === "btts") return p.p_btts_yes !== undefined;
      return true;
    });
  }, [items, market, query]);

  return <main className="section pageSection">
    <nav className="workspaceNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/performance">Performance</a><a href="/coverage">Coverage</a><a href="/premium/predictions">Advanced</a><a href="/dashboard">Dashboard</a></div></nav>
    <div className="eyebrow">MATCH INTELLIGENCE</div>
    <h2>Latest predictions</h2>
    <p className="sectionLead">Explore probability-led match forecasts. Filter by team, competition or prediction market.</p>
    <div className="predictionFilters">
      <input aria-label="Search teams or competitions" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search team or competition…" />
      <select aria-label="Prediction market" value={market} onChange={(e) => setMarket(e.target.value as Market)}>
        <option value="all">All available markets</option>
        <option value="home">Home win</option>
        <option value="draw">Draw</option>
        <option value="away">Away win</option>
        <option value="over">Over 2.5 goals</option>
        <option value="btts">Both teams to score</option>
      </select>
    </div>
    <AdSlot placement="predictions" />
    <div className="predictionCount">{filtered.length} matches</div>
    {loading ? <div className="empty"><h3>Loading match intelligence…</h3><p>Connecting to the KFI prediction feed.</p></div> :
      error ? <div className="empty"><h3>Prediction feed unavailable</h3><p>{error}</p><p>The internal Streamlit analytics application remains separate.</p></div> :
      filtered.length === 0 ? <div className="empty"><h3>No matching predictions</h3><p>Try another team, competition or market filter.</p></div> :
      <div className="predictionList">{filtered.map((p, i) => <article className="prediction" key={p.prediction_id ?? p.fixture_id ?? i}>
        <div className="predictionFixture">
          <small>{p.competition ?? "Football"} · {p.fixture_date ?? "Fixture date pending"}</small>
          <h3>{p.home_team ?? "Home"} <span>vs</span> {p.away_team ?? "Away"}</h3>
          <div className="probabilityRow">
            <span>Home <b>{probability(p.p_home)}</b></span>
            <span>Draw <b>{probability(p.p_draw)}</b></span>
            <span>Away <b>{probability(p.p_away)}</b></span>
          </div>
        </div>
        <div className="predictionPick"><small>{market === "all" ? "1X2 outlook" : "Selected market"}</small><strong>{marketPick(p, market)}</strong>
          {market === "all" && <small>Over 2.5: {probability(p.p_over_2_5)} · BTTS: {probability(p.p_btts_yes)}</small>}
          {p.fixture_id != null && <a className="matchLink" href={`/matches/${encodeURIComponent(String(p.fixture_id))}`}>View match analysis →</a>}
        </div>
        {p.model_status && <p className="fine">{p.model_status}{typeof p.history_n === "number" ? ` · ${p.history_n} prior competition matches` : ""}</p>}
      </article>)}</div>}
    <p className="fine">Predictions are statistical estimates, not guarantees. Historical model performance and data coverage should be reviewed before relying on any forecast.</p>
  </main>;
}
