"use client";

import WorkspaceNav from "@/components/WorkspaceNav";
import { FormEvent, useEffect, useMemo, useState } from "react";
import AdSlot from "@/components/AdSlot";

type Fixture = {
  fixture_id?: string | number;
  date?: string;
  kickoff_time_local?: string;
  status?: string;
  league?: string;
  competition?: string;
  country?: string;
  season?: string;
  home_team?: string;
  away_team?: string;
  home_goals?: number | null;
  away_goals?: number | null;
};

type Facet = { competition: string; country?: string | null; seasons?: string[] };
type FixtureResponse = { items?: Fixture[]; count?: number; limit?: number; offset?: number };

const apiBase = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");

function readableStatus(status?: string) {
  const value = (status ?? "NS").toUpperCase();
  const labels: Record<string, string> = {
    NS: "Scheduled", TBD: "Time TBC", SCHEDULED: "Scheduled", TIMED: "Scheduled",
    LIVE: "Live", IN_PLAY: "Live", "1H": "Live", "2H": "Live", HT: "Half time",
    FT: "Full time", AET: "After extra time", PEN: "Penalties",
    PST: "Postponed", CANC: "Cancelled", SUSP: "Suspended",
  };
  return labels[value] ?? value;
}

function localDate(date: Date) {
  return new Date(date.getTime() - date.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
}

export default function FixturesPage() {
  const [items, setItems] = useState<Fixture[]>([]);
  const [facets, setFacets] = useState<Facet[]>([]);
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [competition, setCompetition] = useState("");
  const [country, setCountry] = useState("");
  const [season, setSeason] = useState("");
  const [status, setStatus] = useState("");
  const [query, setQuery] = useState("");
  const [pageSize, setPageSize] = useState(25);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [total, setTotal] = useState(0);

  useEffect(() => {
    const today = new Date();
    const end = new Date(today);
    end.setDate(end.getDate() + 14);
    setDateFrom(localDate(today));
    setDateTo(localDate(end));

    const base = apiBase();
    if (!base) return;
    fetch(`${base}/v1/competitions`, { cache: "no-store" })
      .then((response) => response.ok ? response.json() : null)
      .then((data) => {
        if (Array.isArray(data?.items)) setFacets(data.items);
      })
      .catch(() => undefined);
  }, []);

  async function search(e?: FormEvent, requestedOffset = 0, requestedLimit = pageSize) {
    e?.preventDefault();
    const base = apiBase();
    if (!base) {
      setError("The KFI data API has not been configured.");
      setLoading(false);
      return;
    }
    if (dateFrom && dateTo && dateTo < dateFrom) {
      setError("The end date must be on or after the start date.");
      setItems([]);
      setTotal(0);
      setLoading(false);
      return;
    }

    setLoading(true);
    setError("");
    const params = new URLSearchParams({
      limit: String(requestedLimit),
      offset: String(requestedOffset),
    });
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (competition) params.set("competition", competition);
    if (country) params.set("country", country);
    if (season) params.set("season", season);
    if (status) params.set("status", status);
    if (query.trim()) params.set("q", query.trim());

    try {
      const response = await fetch(`${base}/v1/fixtures?${params.toString()}`, { cache: "no-store" });
      const data: FixtureResponse & { detail?: string } = await response.json();
      if (!response.ok) throw new Error(data.detail ?? "Unable to retrieve fixtures.");
      setItems(Array.isArray(data.items) ? data.items : []);
      setTotal(Number.isFinite(data.count) ? Number(data.count) : 0);
      setOffset(requestedOffset);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to retrieve fixtures.");
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (dateFrom && dateTo) void search(undefined, 0);
    // Date changes deliberately reset pagination and re-run the current filters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dateFrom, dateTo]);

  const countries = useMemo(
    () => Array.from(new Set(facets.map((item) => item.country).filter((value): value is string => Boolean(value)))).sort(),
    [facets],
  );
  const relevantFacets = facets.filter((item) =>
    (!country || item.country === country) &&
    (!competition || item.competition === competition),
  );
  const competitions = useMemo(
    () => Array.from(new Set(facets.filter((item) => !country || item.country === country)
      .map((item) => item.competition).filter(Boolean))).sort(),
    [facets, country],
  );
  const seasons = useMemo(
    () => Array.from(new Set(relevantFacets.flatMap((item) => item.seasons ?? []).filter(Boolean))).sort().reverse(),
    [relevantFacets],
  );
  const pageCount = Math.max(1, Math.ceil(total / pageSize));
  const currentPage = Math.min(pageCount, Math.floor(offset / pageSize) + 1);
  const firstResult = total === 0 ? 0 : offset + 1;
  const lastResult = Math.min(offset + items.length, total);

  function resetAndSearch() {
    void search(undefined, 0);
  }

  return <main className="section pageSection">
    <WorkspaceNav />
    <div className="eyebrow">GLOBAL FOOTBALL CATALOGUE</div>
    <h2>Discover fixtures</h2>
    <p className="sectionLead">Search the competitions and matches currently represented in KFI's connected data sources. Filter by season and date, then move through the complete matching result set.</p>
    <form className="fixtureFilters" onSubmit={(event) => void search(event, 0)}>
      <label>Team or club<input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search a team…" /></label>
      <label>Country<select value={country} onChange={(event) => { setCountry(event.target.value); setCompetition(""); setSeason(""); }}><option value="">All countries</option>{countries.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
      <label>Competition<select value={competition} onChange={(event) => { setCompetition(event.target.value); setSeason(""); }}><option value="">All competitions</option>{competitions.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
      <label>Season<select value={season} onChange={(event) => setSeason(event.target.value)}><option value="">All seasons</option>{seasons.map((value) => <option key={value} value={value}>{value}</option>)}</select></label>
      <label>Match status<select value={status} onChange={(event) => setStatus(event.target.value)}><option value="">All statuses</option><option value="NS">Scheduled</option><option value="LIVE">Live</option><option value="FT">Finished</option><option value="PST">Postponed</option></select></label>
      <label>From<input type="date" value={dateFrom} onChange={(event) => setDateFrom(event.target.value)} /></label>
      <label>To<input type="date" value={dateTo} onChange={(event) => setDateTo(event.target.value)} /></label>
      <button type="submit" className="checkoutButton" disabled={loading}>{loading ? "Searching…" : "Search fixtures"}</button>
    </form>
    <div className="fixtureFilterActions">
      <button type="button" className="textButton" onClick={() => { setQuery(""); setCountry(""); setCompetition(""); setSeason(""); setStatus(""); setDateFrom(""); setDateTo(""); setOffset(0); }}>Clear filters</button>
      <span>{facets.length.toLocaleString()} competition-country combinations · {seasons.length.toLocaleString()} seasons in current selection</span>
    </div>
    <AdSlot placement="fixtures" />
    <div className="fixtureResultsHead">
      <strong>{total.toLocaleString()} fixtures found</strong>
      <span>{total === 0 ? "No results" : `Showing ${firstResult.toLocaleString()}–${lastResult.toLocaleString()} of ${total.toLocaleString()}`}</span>
      <label>Rows per page<select value={pageSize} onChange={(event) => { const next = Number(event.target.value); setPageSize(next); void search(undefined, 0, next); }}><option value={25}>25</option><option value={50}>50</option><option value={100}>100</option></select></label>
    </div>
    {loading ? <div className="empty"><h3>Loading fixtures…</h3><p>Searching the KFI catalogue.</p></div> :
      error ? <div className="empty"><h3>Fixture catalogue unavailable</h3><p>{error}</p><button type="button" className="checkoutButton" onClick={() => void search(undefined, offset)}>Try again</button></div> :
      items.length === 0 ? <div className="empty"><h3>No fixtures found for these filters</h3><p>Try a wider date range or remove one of the filters.</p></div> :
      <div className="fixtureList">{items.map((fixture, index) => <article className="fixtureCard" key={fixture.fixture_id ?? index}>
        <div className="fixtureMeta"><span>{fixture.country || "International"} · {fixture.league ?? fixture.competition ?? "Competition"}{fixture.season ? ` · ${fixture.season}` : ""}</span><b className={["LIVE", "IN_PLAY", "1H", "2H", "HT", "ET", "P"].includes((fixture.status ?? "").toUpperCase()) ? "fixtureLive" : ""}>{readableStatus(fixture.status)}</b></div>
        <div className="fixtureTeams"><strong>{fixture.home_team ?? "Home"}</strong><span>{fixture.home_goals != null && fixture.away_goals != null ? `${fixture.home_goals} – ${fixture.away_goals}` : "vs"}</span><strong>{fixture.away_team ?? "Away"}</strong></div>
        <div className="fixtureCardFoot"><div className="fixtureDate">{fixture.date ?? "Date pending"}{fixture.kickoff_time_local ? ` · ${fixture.kickoff_time_local}` : ""}</div>{fixture.fixture_id != null && <a className="matchLink" href={`/matches/${encodeURIComponent(String(fixture.fixture_id))}`}>Open match centre →</a>}</div>
      </article>)}</div>}
    {!loading && !error && total > 0 && <nav className="fixturePagination" aria-label="Fixture result pages">
      <button type="button" className="checkoutButton" onClick={() => void search(undefined, Math.max(0, offset - pageSize))} disabled={offset === 0}>Previous</button>
      <span>Page {currentPage.toLocaleString()} of {pageCount.toLocaleString()}</span>
      <button type="button" className="checkoutButton" onClick={() => void search(undefined, offset + pageSize)} disabled={offset + items.length >= total}>Next</button>
    </nav>}
    <p className="fine">Coverage depends on the competitions and seasons supplied by the connected data providers. KFI does not claim complete worldwide fixture coverage.</p>
  </main>;
}
