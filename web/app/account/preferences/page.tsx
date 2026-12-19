"use client";

import WorkspaceNav from "@/components/WorkspaceNav";
import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type WatchItem = { id: string; entity_type: "team" | "competition"; entity_key: string; entity_label: string };
type Preferences = {
  match_kickoff: boolean; match_status: boolean; prediction_updates: boolean;
  settlement_updates: boolean; in_app_enabled: boolean; email_enabled: boolean;
  quiet_hours_enabled: boolean; quiet_hours_start: string | null;
  quiet_hours_end: string | null; timezone: string;
};
const defaults: Preferences = {
  match_kickoff: true, match_status: true, prediction_updates: true,
  settlement_updates: true, in_app_enabled: true, email_enabled: false,
  quiet_hours_enabled: false, quiet_hours_start: "22:00",
  quiet_hours_end: "07:00", timezone: Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC",
};
const api = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

export default function PreferencesPage() {
  const [items, setItems] = useState<WatchItem[]>([]);
  const [prefs, setPrefs] = useState<Preferences>(defaults);
  const [kind, setKind] = useState<"team" | "competition">("team");
  const [label, setLabel] = useState("");
  const [suggestions, setSuggestions] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  async function request(path: string, method = "GET", body?: unknown) {
    const { data } = await supabaseBrowser().auth.getSession();
    const token = data.session?.access_token;
    if (!token) { window.location.assign("/login"); throw new Error("Sign in required."); }
    const base = api();
    if (!base) throw new Error("KFI API is not configured.");
    const response = await fetch(base + path, {
      method, headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      ...(body === undefined ? {} : { body: JSON.stringify(body) }),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Request failed.");
    return result;
  }

  async function load() {
    setLoading(true); setError("");
    try {
      const [watchlist, preferences] = await Promise.all([
        request("/v1/account/watchlist"), request("/v1/account/alert-preferences"),
      ]);
      const base = api();
      if (base) {
        const [fixtureResponse, competitionResponse] = await Promise.all([
          fetch(`${base}/v1/fixtures?limit=250&offset=0`, { cache: "no-store" }),
          fetch(`${base}/v1/competitions`, { cache: "no-store" }),
        ]);
        const [fixtureData, competitionData] = await Promise.all([
          fixtureResponse.ok ? fixtureResponse.json() : Promise.resolve({}),
          competitionResponse.ok ? competitionResponse.json() : Promise.resolve({}),
        ]);
        const teams = (Array.isArray(fixtureData.items) ? fixtureData.items : [])
          .flatMap((fixture: Record<string, unknown>) => [fixture.home_team, fixture.away_team])
          .filter((value: unknown): value is string => typeof value === "string" && value.trim().length > 0);
        const competitions = (Array.isArray(competitionData.items) ? competitionData.items : [])
          .map((item: Record<string, unknown>) => item.competition)
          .filter((value: unknown): value is string => typeof value === "string" && value.trim().length > 0);
        setSuggestions(Array.from(new Set([...teams, ...competitions])).sort((a, b) => a.localeCompare(b)));
      }
      setItems(Array.isArray(watchlist.items) ? watchlist.items : []);
      setPrefs({ ...defaults, ...preferences, quiet_hours_start: preferences.quiet_hours_start || defaults.quiet_hours_start, quiet_hours_end: preferences.quiet_hours_end || defaults.quiet_hours_end });
    } catch (e) { setError(e instanceof Error ? e.message : "Could not load preferences."); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  async function addItem(e: React.FormEvent) {
    e.preventDefault(); setBusy(true); setNotice(""); setError("");
    try {
      const entityLabel = label.trim();
      if (!entityLabel) throw new Error("Select or enter a team or competition.");
      await request("/v1/account/watchlist", "POST", {
        entity_type: kind, entity_key: entityLabel, entity_label: entityLabel, metadata: {},
      });
      setLabel(""); setNotice("Saved to your watchlist."); await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not save item."); }
    finally { setBusy(false); }
  }
  async function removeItem(item: WatchItem) {
    setBusy(true); setNotice(""); setError("");
    try {
      await request(`/v1/account/watchlist/${item.entity_type}/${encodeURIComponent(item.entity_key)}`, "DELETE");
      setItems(current => current.filter(x => x.id !== item.id)); setNotice("Watchlist item removed.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not remove item."); }
    finally { setBusy(false); }
  }
  async function savePrefs() {
    setBusy(true); setNotice(""); setError("");
    try { const result = await request("/v1/account/alert-preferences", "PATCH", prefs); setPrefs({ ...defaults, ...result }); setNotice("Alert preferences saved."); }
    catch (e) { setError(e instanceof Error ? e.message : "Could not save preferences."); }
    finally { setBusy(false); }
  }
  const toggle = (field: keyof Preferences) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setPrefs(current => ({
      ...current,
      [field]: e.target.checked,
      ...(field === "quiet_hours_enabled" && e.target.checked ? {
        quiet_hours_start: current.quiet_hours_start || defaults.quiet_hours_start,
        quiet_hours_end: current.quiet_hours_end || defaults.quiet_hours_end,
      } : {}),
    }));

  return <main className="section pageSection">
    <WorkspaceNav />
    <div className="eyebrow">PERSONAL WORKSPACE</div>
    <h2>Saved teams, competitions & alerts</h2>
    <p className="sectionLead">Build a personal watchlist and configure the match and prediction updates you want to receive.</p>
    {loading ? <div className="empty"><h3>Loading your preferences…</h3></div> : <>
      {error && <div className="empty"><p>{error}</p></div>}
      {notice && <p role="status" className="fine">{notice}</p>}
      <section className="matchPanel">
        <h3>Your watchlist</h3>
        <form onSubmit={addItem} className="watchlistForm">
          <select aria-label="Watchlist type" value={kind} onChange={e => setKind(e.target.value as "team" | "competition")}>
            <option value="team">Team</option><option value="competition">Competition</option>
          </select>
          <input aria-label="Search teams or competitions" list="kfi-watchlist-options" placeholder={kind === "team" ? "Search or enter a team name" : "Search or enter a competition name"} value={label} onChange={e => setLabel(e.target.value)} required maxLength={160}/>
          <datalist id="kfi-watchlist-options">{suggestions.map(value => <option key={value} value={value}/>)}</datalist>
          <button className="primary" disabled={busy || !label.trim()}>{busy ? "Saving…" : "Add to watchlist"}</button>
        </form>
        {items.length === 0 ? <p className="fine">No saved teams or competitions yet.</p> :
          <div className="watchlistItems">{items.map(item => <div className="marketProbability" key={item.id}>
            <span>{item.entity_type.toUpperCase()}</span><strong>{item.entity_label}</strong>
            <button className="matchLink" disabled={busy} onClick={() => void removeItem(item)}>Remove</button>
          </div>)}</div>}
      </section>
      <section className="matchPanel">
        <h3>Alert preferences</h3>
        <div className="marketProbabilityGrid">
          {([
            ["match_kickoff", "Match kickoff reminders"], ["match_status", "Match status changes"],
            ["prediction_updates", "Prediction updates"], ["settlement_updates", "Settlement and correction updates"],
            ["in_app_enabled", "In-app notifications"], ["email_enabled", "Email notifications"],
            ["quiet_hours_enabled", "Enable quiet hours"],
          ] as [keyof Preferences, string][]).map(([field, label]) => <label className="marketProbability" key={field}>
            <span>{label}</span><input type="checkbox" checked={Boolean(prefs[field])} onChange={toggle(field)}/>
          </label>)}
        </div>
        {prefs.quiet_hours_enabled && <div className="predictionFilters">
          <label>Quiet hours start<input type="time" value={prefs.quiet_hours_start || "22:00"} onChange={e => setPrefs(p => ({ ...p, quiet_hours_start: e.target.value }))}/></label>
          <label>Quiet hours end<input type="time" value={prefs.quiet_hours_end || "07:00"} onChange={e => setPrefs(p => ({ ...p, quiet_hours_end: e.target.value }))}/></label>
        </div>}
        <div className="preferenceActions">
          <label className="timezoneField">Time zone (IANA)<input value={prefs.timezone} maxLength={80} placeholder="e.g. Africa/Addis_Ababa" onChange={e => setPrefs(p => ({ ...p, timezone: e.target.value }))}/></label>
          <button className="primary" disabled={busy} onClick={() => void savePrefs()}>{busy ? "Saving…" : "Save alert preferences"}</button>
        </div>
        <p className="fine">These settings are saved to your account. Automated delivery still depends on the scheduled notification worker and configured email provider.</p>
      </section>
    </>}
  </main>;
}
