"use client";

import WorkspaceNav from "@/components/WorkspaceNav";
import AdSlot from "@/components/AdSlot";

import { useEffect, useMemo, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type Forecast = Record<string, unknown>;
type Market = "all" | "1x2" | "goals" | "btts" | "double" | "score" | "corners" | "cards";

const pct = (value: unknown) => {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${(value <= 1 ? value * 100 : value).toFixed(1)}%`;
};
const num = (value: unknown) => typeof value === "number" && Number.isFinite(value) ? value.toFixed(2) : "—";

function marketValues(p: Forecast): { group: Market; label: string; value: string }[] {
  const fields: [Market, string, string][] = [
    ["1x2", "Home win", "p_home"], ["1x2", "Draw", "p_draw"], ["1x2", "Away win", "p_away"],
    ["goals", "Over 0.5 goals", "p_over_0_5"], ["goals", "Under 0.5 goals", "p_under_0_5"],
    ["goals", "Over 1.5 goals", "p_over_1_5"], ["goals", "Under 1.5 goals", "p_under_1_5"], ["goals", "Over 2.5 goals", "p_over_2_5"],
    ["goals", "Under 2.5 goals", "under_2_5"], ["goals", "Over 3.5 goals", "over_3_5"],
    ["goals", "Under 3.5 goals", "under_3_5"],
    ["goals", "Over 4.5 goals", "p_over_4_5"], ["goals", "Under 4.5 goals", "p_under_4_5"],
    ["goals", "Over 5.5 goals", "p_over_5_5"], ["goals", "Under 5.5 goals", "p_under_5_5"],
    ["btts", "BTTS — Yes", "p_btts_yes"], ["btts", "BTTS — No", "btts_no"],
    ["double", "Home or Draw", "home_or_draw"], ["double", "Away or Draw", "away_or_draw"],
    ["double", "Home or Away", "home_or_away"],
    ["corners", "Corners Over 7.5", "corners_over_7_5"],
    ["corners", "Corners Over 8.5", "corners_over_8_5"],
    ["corners", "Corners Over 9.5", "corners_over_9_5"],
    ["corners", "Corners Over 10.5", "corners_over_10_5"], ["corners", "Corners Over 11.5", "corners_over_11_5"],
    ["cards", "Yellow cards Over 1.5", "yellow_over_1_5"],
    ["cards", "Yellow cards Over 2.5", "yellow_over_2_5"],
    ["cards", "Yellow cards Over 3.5", "yellow_over_3_5"],
    ["cards", "Yellow cards Over 4.5", "yellow_over_4_5"], ["cards", "Yellow cards Over 5.5", "yellow_over_5_5"],
    ["cards", "Red cards Over 0.5", "red_over_0_5"], ["cards", "Red cards Over 1.5", "red_over_1_5"],
  ];
  return fields.flatMap(([group, label, key]) => {
    const alias: Record<string, string> = {
      p_home: "home_win", p_draw: "draw", p_away: "away_win",
      over_1_5: "p_over_1_5", over_2_5: "p_over_2_5",
      under_2_5: "p_under_2_5", over_3_5: "p_over_3_5",
      under_3_5: "p_under_3_5", btts_no: "p_btts_no",
      home_or_draw: "p_home_or_draw", away_or_draw: "p_away_or_draw",
      home_or_away: "p_home_or_away",
    };
    const value = p[key] ?? p[alias[key] ?? ""];
    return typeof value === "number" ? [{ group, label, value: pct(value) }] : [];
  });
}

export default function PremiumPredictionsPage() {
  const [items, setItems] = useState<Forecast[]>([]);
  const [market, setMarket] = useState<Market>("all");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [plan, setPlan] = useState("");
  const [savedIds, setSavedIds] = useState<Set<string>>(new Set());
  const [savedItems, setSavedItems] = useState<Forecast[]>([]);
  const [savedOnly, setSavedOnly] = useState(false);
  const [savingPrediction, setSavingPrediction] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const { data, error: authError } = await supabaseBrowser().auth.getSession();
        if (authError) throw authError;
        const token = data.session?.access_token;
        if (!token) { window.location.assign("/login"); return; }
        const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
        if (!base) throw new Error("The KFI data API has not been configured.");
        const response = await fetch(`${base}/v1/premium/predictions?limit=200`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const body = await response.json();
        if (response.status === 403) throw new Error("An active KFI membership is required to access the subscriber prediction centre.");
        if (!response.ok) throw new Error(body.detail ?? "Unable to load subscriber forecasts.");
        const savedResponse = await fetch(`${base}/v1/account/saved-predictions?limit=500`, {
          headers: { Authorization: `Bearer ${token}` },
        });
        const savedBody = savedResponse.ok ? await savedResponse.json() : { items: [] };
        if (active) {
          setItems(Array.isArray(body.items) ? body.items : []);
          setPlan(String(body.subscriber_plan ?? ""));
          setSavedItems(Array.isArray(savedBody.items) ? savedBody.items : []);
          setSavedIds(new Set((Array.isArray(savedBody.items) ? savedBody.items : [])
            .map((item: Forecast) => String(item.saved_prediction_id ?? item.prediction_id ?? ""))
            .filter(Boolean)));
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to load predictions.");
      } finally { if (active) setLoading(false); }
    }
    void load();
    return () => { active = false; };
  }, []);

  async function toggleSavedPrediction(p: Forecast) {
    const predictionId = String(p.prediction_id ?? "");
    const fixtureId = String(p.fixture_id ?? "");
    if (!predictionId || !fixtureId || savingPrediction) return;
    setSavingPrediction(predictionId); setError("");
    try {
      const { data } = await supabaseBrowser().auth.getSession();
      const token = data.session?.access_token;
      if (!token) throw new Error("Sign in is required.");
      const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
      if (!base) throw new Error("The KFI data API has not been configured.");
      const isSaved = savedIds.has(predictionId);
      const response = await fetch(
        isSaved
          ? `${base}/v1/account/saved-predictions/${encodeURIComponent(predictionId)}`
          : `${base}/v1/account/saved-predictions`,
        {
          method: isSaved ? "DELETE" : "POST",
          headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
          ...(isSaved ? {} : { body: JSON.stringify({ prediction_id: predictionId, fixture_id: fixtureId }) }),
        },
      );
      const result = await response.json();
      if (!response.ok) throw new Error(result.detail ?? "Could not update saved prediction history.");
      setSavedIds(current => {
        const next = new Set(current);
        if (isSaved) next.delete(predictionId); else next.add(predictionId);
        return next;
      });
      setSavedItems(current => isSaved
        ? current.filter(item => String(item.prediction_id ?? "") !== predictionId)
        : [p, ...current.filter(item => String(item.prediction_id ?? "") !== predictionId)]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not update saved prediction history.");
    } finally { setSavingPrediction(""); }
  }

  const allItems = useMemo(() => {
    const combined = new Map<string, Forecast>();
    [...items, ...savedItems].forEach((item, index) => {
      const key = String(item.prediction_id ?? item.fixture_id ?? index);
      combined.set(key, item);
    });
    return Array.from(combined.values());
  }, [items, savedItems]);

  const matchingFixtures = useMemo(() => {
    const term = query.trim().toLowerCase();
    return allItems.filter((p) => {
      const identity = [p.home_team, p.away_team, p.competition].filter(Boolean).join(" ").toLowerCase();
      return (!term || identity.includes(term))
        && (!savedOnly || savedIds.has(String(p.prediction_id ?? "")));
    });
  }, [allItems, query, savedOnly, savedIds]);

  const filtered = useMemo(() => {
    return matchingFixtures.filter((p) => {
      if (market === "all") return true;
      if (market === "score") return Boolean(p.top_scores || p.top_score || p.top_score_candidates);
      return marketValues(p).some((x) => x.group === market);
    });
  }, [matchingFixtures, market]);

  return <main className="section pageSection">
    <WorkspaceNav />
    <div className="eyebrow">SUBSCRIBER WORKSPACE {plan ? `· ${plan.toUpperCase()}` : ""}</div>
    <h2>Advanced prediction centre</h2>
    <p className="sectionLead">Explore detailed model probabilities across match outcomes, goal totals, double chance, scorelines, corners and cards.</p>
    <AdSlot placement="premium" />
    <div className="predictionFilters">
      <input aria-label="Search teams or competitions" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search team or competition…" />
      <select aria-label="Advanced market filter" value={market} onChange={(e) => setMarket(e.target.value as Market)}>
        <option value="all">All markets</option><option value="1x2">1X2</option><option value="goals">Over / Under goals</option>
        <option value="btts">Both teams to score</option><option value="double">Double chance</option>
        <option value="score">Correct score</option><option value="corners">Corners</option><option value="cards">Cards</option>
      </select>
      <label className="fine"><input type="checkbox" checked={savedOnly} onChange={e => setSavedOnly(e.target.checked)} /> Show saved predictions only ({savedIds.size})</label>
    </div>
    {loading ? <div className="empty"><h3>Loading subscriber forecasts…</h3></div> :
      error ? <div className="empty"><h3>Subscriber access unavailable</h3><p>{error}</p><a className="matchLink" href="/account">Review membership →</a></div> :
      filtered.length === 0 ? <div className="empty"><h3>{matchingFixtures.length === 0 ? "No fixtures match this search" : market === "all" ? "No forecasts are available" : "This market is unavailable for the selected fixtures"}</h3><p>{matchingFixtures.length === 0 ? "Try a different team or competition search." : market === "all" ? "There are no forecast records available for these fixtures yet." : "The model has not generated this market for the matching fixtures, usually because the required historical statistics are insufficient. Choose another market or clear the search to view other available forecasts."}</p></div> :
      <div className="premiumPredictionList">{filtered.map((p, i) => {
        const values = marketValues(p).filter((x) => market === "all" || x.group === market);
        const availability = p.market_availability && typeof p.market_availability === "object"
          ? p.market_availability as Record<string, unknown> : {};
        const unavailableMarkets = [
          availability.corners === false ? "Corners unavailable — insufficient validated match-event statistics." : null,
          availability.yellow_cards === false ? "Yellow-card markets unavailable — insufficient validated event statistics." : null,
          availability.red_cards === false ? "Red-card markets unavailable — insufficient validated event statistics." : null,
        ].filter((item): item is string => Boolean(item));
        return <article className="matchPanel" key={String(p.prediction_id ?? p.fixture_id ?? i)}>
          <div className="matchPanelHead"><div><small>{String(p.competition ?? "Football")} · {String(p.fixture_date ?? p.date ?? "Date pending")}</small><h3>{String(p.home_team ?? "Home")} <span className="versus">vs</span> {String(p.away_team ?? "Away")}</h3></div>
            {p.fixture_id != null && <a className="matchLink" href={`/matches/${encodeURIComponent(String(p.fixture_id))}`}>Match centre →</a>}
          </div>
          <div className="premiumExtra">
            <button className="matchLink" type="button" disabled={!p.prediction_id || savingPrediction === String(p.prediction_id)}
              onClick={() => void toggleSavedPrediction(p)}>
              {savingPrediction === String(p.prediction_id) ? "Saving…" : savedIds.has(String(p.prediction_id ?? "")) ? "Remove from saved history" : "Save prediction"}
            </button>
          </div>
          {values.length > 0 && <div className="marketProbabilityGrid">{values.map((x) => <div className="marketProbability" key={x.label}><span>{x.label}</span><strong>{x.value}</strong></div>)}</div>}
          {market === "all" && unavailableMarkets.length > 0 && <div className="premiumUnavailableMarkets" role="note">
            {unavailableMarkets.map((message) => <span key={message}>{message}</span>)}
          </div>}
          {(market === "all" || market === "score") && <div className="premiumExtra">
            {p.top_scores ? <p><b>Top scorelines:</b> {String(p.top_scores)}</p> : null}
            {p.top_score ? <p><b>Most likely score:</b> {String(p.top_score)}</p> : null}
            {Array.isArray(p.top_score_candidates) && <p><b>Top score probabilities:</b> {(p.top_score_candidates as Array<Record<string, unknown>>).slice(0, 5).map(x => `${String(x.score)} (${pct(x.probability)})`).join(" · ")}</p>}
            {typeof p.home_xg_model === "number" && <span>Home xG: {num(p.home_xg_model)}</span>}
            {typeof p.away_xg_model === "number" && <span>Away xG: {num(p.away_xg_model)}</span>}
            {typeof p.expected_corners === "number" && <span>Expected corners: {num(p.expected_corners)}</span>}
            {typeof p.expected_yellow_cards === "number" && <span>Expected yellow cards: {num(p.expected_yellow_cards)}</span>}
            {typeof p.expected_red_cards === "number" && <span>Expected red cards: {num(p.expected_red_cards)}</span>}
          </div>}
          <div className="premiumExtra">
            <span>Settlement: {String(p.settlement_status ?? (p.actual_home_goals != null && p.actual_away_goals != null ? "settled" : "pending")).toUpperCase()}</span>
            {p.actual_home_goals != null && p.actual_away_goals != null && <span>Actual result: {String(p.actual_home_goals)}–{String(p.actual_away_goals)}{p.actual_1x2 ? ` · ${String(p.actual_1x2)}` : ""}</span>}
            {p.settled_at_utc ? <span>Settled: {String(p.settled_at_utc)}</span> : null}
            {p.settlement_status === "corrected" ? <span><b>Result corrected:</b> the recorded outcome was updated after an earlier settlement.</span> : null}
          </div>
          <div className="premiumExtra">
            <span>Model version: {String(p.model_version ?? "Not recorded")}</span>
            <span>Training matches: {typeof p.history_n === "number" ? p.history_n : "Not recorded"}</span>
            <span>Training data cutoff: {String(p.training_cutoff ?? "Not recorded")}</span>
            <span>Calibration: {String(p.calibration_status ?? "Not recorded")}</span>
          </div>
          <p className="fine">{String(p.model_status ?? "Model status not recorded")} · Generated: {String(p.generated_at_utc ?? "Not recorded")}</p>
        </article>;
      })}</div>}
    <p className="fine">Insufficient-statistics markets are omitted rather than estimated from missing inputs. Probabilities are model outputs, not guarantees.</p>
  </main>;
}
