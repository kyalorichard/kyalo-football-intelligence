"use client";

import { FormEvent, useEffect, useState } from "react";
import AdSlot from "@/components/AdSlot";

type Fixture = {
  fixture_id?: string | number;
  date?: string;
  kickoff_time_local?: string;
  status?: string;
  league?: string;
  competition?: string;
  country?: string;
  home_team?: string;
  away_team?: string;
  home_goals?: number | null;
  away_goals?: number | null;
};

type Facet = { competition: string; country?: string | null };

const apiBase = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

function readableStatus(status?: string) {
  const value = (status ?? "NS").toUpperCase();
  const labels: Record<string, string> = {
    NS: "Scheduled", TBD: "Time TBC", SCHEDULED: "Scheduled", TIMED: "Scheduled",
    LIVE: "Live", IN_PLAY: "Live", FT: "Full time", AET: "After extra time",
    PEN: "Penalties", PST: "Postponed", CANC: "Cancelled", SUSP: "Suspended",
  };
  return labels[value] ?? value;
}

export default function FixturesPage() {
  const [items, setItems] = useState<Fixture[]>([]);
  const [facets, setFacets] = useState<Facet[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [competition, setCompetition] = useState("");
  const [country, setCountry] = useState("");
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const today = new Date();
    const end = new Date(today);
    end.setDate(end.getDate() + 14);
    const iso = (d: Date) => new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
    setDateFrom(iso(today));
    setDateTo(iso(end));
    const base = apiBase();
    if (!base) return;
    fetch(`${base}/v1/competitions`)
      .then((r) => r.ok ? r.json() : null)
      .then((data) => { if (Array.isArray(data?.items)) setFacets(data.items); })
      .catch(() => undefined);
  }, []);

  async function search(e?: FormEvent) {
    e?.preventDefault();
    const base = apiBase();
    if (!base) { setError("The KFI data API has not been configured."); setLoading(false); return; }
    setLoading(true); setError("");
    const params = new URLSearchParams({ limit: "100" });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (competition) params.set("competition", competition);
    if (country) params.set("country", country);
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());
    try {
      const response = await fetch(`${base}/v1/fixtures?${params.toString()}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Unable to retrieve fixtures.");
      setItems(Array.isArray(data.items) ? data.items : []);
      setTotal(Number(data.count ?? 0));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to retrieve fixtures.");
      setItems([]); setTotal(0);
    } finally { setLoading(false); }
  }

  useEffect(() => { if (dateFrom && dateTo) void search(); }, [dateFrom, dateTo]);

  const countries = Array.from(new Set(facets.map((x) => x.country).filter((x): x is string => Boolean(x)))).sort();
  const competitions = facets.filter((x) => !country || x.country === country).map((x) => x.competition).filter(Boolean);
  const uniqueCompetitions = Array.from(new Set(competitions)).sort();

  return <main className="section pageSection">
    <nav className="workspaceNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/performance">Performance</a><a href="/coverage">Coverage</a><a href="/premium/predictions">Advanced</a><a href="/dashboard">Dashboard</a></div></nav>
    <div className="eyebrow">GLOBAL FOOTBALL CATALOGUE</div>
    <h2>Discover fixtures</h2>
    <p className="sectionLead">Search the competitions and matches currently represented in KFI's connected data sources.</p>
    <form className="fixtureFilters" onSubmit={search}>
      <label>Team or club<input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search a team…" /></label>
      <label>Country<select value={country} onChange={(e) => { setCountry(e.target.value); setCompetition(""); }}><option value="">All countries</option>{countries.map((x) => <option key={x}>{x}</option>)}</select></label>
      <label>Competition<select value={competition} onChange={(e) => setCompetition(e.target.value)}><option value="">All competitions</option>{uniqueCompetitions.map((x) => <option key={x}>{x}</option>)}</select></label>
      <label>Match status<select value={status} onChange={(e) => setStatus(e.target.value)}><option value="">All statuses</option><option value="NS">Scheduled</option><option value="LIVE">Live</option><option value="FT">Finished</option><option value="PST">Postponed</option></select></label>
      <label>From<input type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} /></label>
      <label>To<input type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} /></label>
      <button type="submit" className="checkoutButton">Search fixtures</button>
    </form>
    <AdSlot placement="fixtures" />
    <div className="fixtureResultsHead"><strong>{total.toLocaleString()} fixtures found</strong><span>Showing up to 100 results</span></div>
    {loading ? <div className="empty"><h3>Loading fixtures…</h3><p>Searching the KFI catalogue.</p></div> :
      error ? <div className="empty"><h3>Fixture catalogue unavailable</h3><p>{error}</p></div> :
      items.length === 0 ? <div className="empty"><h3>No fixtures found for these filters</h3><p>Try a wider date range or remove one of the filters.</p></div> :
      <div className="fixtureList">{items.map((f, i) => <article className="fixtureCard" key={f.fixture_id ?? i}>
        <div className="fixtureMeta"><span>{f.country || "International"} · {f.league ?? f.competition ?? "Competition"}</span><b>{readableStatus(f.status)}</b></div>
        <div className="fixtureTeams"><strong>{f.home_team ?? "Home"}</strong><span>{f.home_goals != null && f.away_goals != null ? `${f.home_goals} – ${f.away_goals}` : "vs"}</span><strong>{f.away_team ?? "Away"}</strong></div>
        <div className="fixtureCardFoot"><div className="fixtureDate">{f.date ?? "Date pending"}{f.kickoff_time_local ? ` · ${f.kickoff_time_local}` : ""}</div>{f.fixture_id != null && <a className="matchLink" href={`/matches/${encodeURIComponent(String(f.fixture_id))}`}>Open match centre →</a>}</div>
      </article>)}</div>}
    <p className="fine">Coverage depends on the competitions and seasons supplied by the connected data providers. KFI does not claim complete worldwide fixture coverage.</p>
  </main>;
}
