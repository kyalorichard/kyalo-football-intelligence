"use client";

import WorkspaceNav from "@/components/WorkspaceNav";
import AdSlot from "@/components/AdSlot";

import { useEffect, useState } from "react";

type Summary = {
  fixtures: number;
  countries: number;
  competitions: number;
  seasons: number;
  last_database_update: string | null;
  last_provider_retrieval: string | null;
};
type Country = { country: string; fixtures: number; competitions: number; seasons: number };
type Competition = { country: string; competition: string; fixtures: number; seasons: number; last_retrieval: string | null };
type Source = { source: string; fixtures: number };
type SeasonCoverage = { country: string; competition: string; season: string; fixtures: number };
type ProviderHealth = { provider: string; runs: number; successful_runs: number; partial_runs: number; failed_runs: number; last_finished_at: string | null; latest_status: "success" | "partial" | "failed" | null; latest_error: string | null };
type Coverage = { summary: Summary; countries: Country[]; competitions: Competition[]; sources: Source[]; season_coverage: SeasonCoverage[]; provider_health: ProviderHealth[]; provider_health_available: boolean; coverage_note: string };

const apiBase = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
const number = (value: number) => value.toLocaleString();
const dateTime = (value: string | null) => value ? new Date(value).toLocaleString() : "Not recorded";

export default function CoveragePage() {
  const [data, setData] = useState<Coverage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [query, setQuery] = useState("");

  async function load() {
    const base = apiBase();
    if (!base) { setError("The KFI data API has not been configured."); setLoading(false); return; }
    setLoading(true); setError("");
    try {
      const response = await fetch(`${base}/v1/coverage`, { cache: "no-store" });
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail ?? "Unable to load catalogue coverage.");
      setData(body as Coverage);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Unable to load catalogue coverage.");
    } finally { setLoading(false); }
  }

  useEffect(() => { void load(); }, []);

  const competitions = (data?.competitions ?? []).filter((item) =>
    (!countryFilter || item.country === countryFilter) &&
    (!query.trim() || `${item.competition} ${item.country}`.toLowerCase().includes(query.trim().toLowerCase()))
  );
  const countries = data?.countries ?? [];
  const seasonsFor = (country: string, competition: string) =>
    (data?.season_coverage ?? []).filter((item) => item.country === country && item.competition === competition);

  return <main className="section pageSection coveragePage">
    <WorkspaceNav />
    <div className="eyebrow">DATA OPERATIONS</div>
    <h2>Global coverage monitor</h2>
    <p className="sectionLead">Inspect the countries, competitions, seasons and data sources currently represented in the KFI fixture catalogue.</p>
    <AdSlot placement="coverage" />

    {error && <div className="error">{error}</div>}
    {loading && <div className="empty"><h3>Loading coverage data…</h3><p>Reading the current fixture catalogue.</p></div>}
    {!loading && !error && data && <>
      <div className="coverageMetrics">
        <article className="dashboardMetric"><small>Stored fixtures</small><strong>{number(data.summary.fixtures)}</strong></article>
        <article className="dashboardMetric"><small>Countries represented</small><strong>{number(data.summary.countries)}</strong></article>
        <article className="dashboardMetric"><small>Competitions represented</small><strong>{number(data.summary.competitions)}</strong></article>
        <article className="dashboardMetric"><small>Seasons represented</small><strong>{number(data.summary.seasons)}</strong></article>
      </div>

      <section className="coveragePanel">
        <div className="coveragePanelHead"><div><div className="eyebrow">CATALOGUE FRESHNESS</div><h3>Latest recorded updates</h3></div><button className="checkoutButton" onClick={() => void load()}>Refresh data</button></div>
        <div className="coverageFreshness">
          <div><small>Last database update</small><strong>{dateTime(data.summary.last_database_update)}</strong></div>
          <div><small>Latest provider retrieval timestamp</small><strong>{dateTime(data.summary.last_provider_retrieval)}</strong></div>
        </div>
      </section>

      <section className="coveragePanel">
        <div className="eyebrow">PROVIDER OPERATIONS</div><h3>Provider freshness and ingestion health</h3>
        {!data.provider_health_available ? <p className="coverageMuted">Provider run telemetry is not yet available in the connected database. This is different from a provider reporting healthy.</p> :
          data.provider_health.length === 0 ? <p className="coverageMuted">No provider runs have been recorded yet.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Provider</th><th>Last run</th><th>Latest status</th><th>Successful</th><th>Partial</th><th>Failed</th><th>Latest error</th></tr></thead><tbody>
            {data.provider_health.map((provider) => <tr key={provider.provider}>
              <td>{provider.provider}</td><td>{dateTime(provider.last_finished_at)}</td>
              <td>{provider.latest_status ?? "Not recorded"}</td><td>{number(provider.successful_runs)}</td>
              <td>{number(provider.partial_runs)}</td><td>{number(provider.failed_runs)}</td>
              <td>{provider.latest_error ?? "None recorded"}</td>
            </tr>)}
          </tbody></table></div>}
        <p className="coverageMuted">Run totals are cumulative records in the operational telemetry table; they are not live provider availability checks.</p>
      </section>

      <section className="coveragePanel">
        <div className="eyebrow">SOURCE CONTRIBUTION</div><h3>Recorded provider contributions</h3>
        {data.sources.length === 0 ? <p className="coverageMuted">No provider attribution is stored with the current fixtures.</p> :
          <div className="coverageSourceList">{data.sources.map((source) => <div className="coverageSource" key={source.source}><span>{source.source}</span><strong>{number(source.fixtures)} fixture records</strong></div>)}</div>}
        <p className="coverageMuted">These figures count fixture records attributed to each source. They are not provider uptime or service-health measurements.</p>
      </section>

      <section className="coveragePanel">
        <div className="coveragePanelHead"><div><div className="eyebrow">GEOGRAPHIC FOOTPRINT</div><h3>Countries represented</h3></div></div>
        {countries.length === 0 ? <p className="coverageMuted">No country information is currently stored.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Country</th><th>Fixtures</th><th>Competitions</th><th>Seasons</th></tr></thead><tbody>
            {countries.map((item) => <tr key={item.country}><td>{item.country}</td><td>{number(item.fixtures)}</td><td>{number(item.competitions)}</td><td>{number(item.seasons)}</td></tr>)}
          </tbody></table></div>}
      </section>

      <section className="coveragePanel">
        <div className="coveragePanelHead"><div><div className="eyebrow">COMPETITION INVENTORY</div><h3>Competitions and seasons</h3></div><span className="coverageMuted">{number(competitions.length)} shown</span></div>
        <div className="coverageFilters">
          <input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Search competition or country…" aria-label="Search competition or country"/>
          <select value={countryFilter} onChange={(event) => setCountryFilter(event.target.value)} aria-label="Filter by country">
            <option value="">All countries</option>{countries.map((item) => <option key={item.country} value={item.country}>{item.country}</option>)}
          </select>
        </div>
        {competitions.length === 0 ? <p className="coverageMuted">No competitions match these filters.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Country</th><th>Competition</th><th>Fixtures</th><th>Season detail</th><th>Last retrieval</th></tr></thead><tbody>
            {competitions.map((item) => {
              const seasonRows = seasonsFor(item.country, item.competition);
              return <tr key={`${item.country}-${item.competition}`}>
                <td>{item.country}</td><td>{item.competition}</td><td>{number(item.fixtures)}</td>
                <td>{seasonRows.length === 0 ? "Season not recorded" : <div className="coverageSeasonList">
                  <strong>{number(item.seasons)} distinct seasons</strong>
                  {seasonRows.map((season) => <span key={season.season}>{season.season} · {number(season.fixtures)} fixtures</span>)}
                </div>}</td>
                <td>{dateTime(item.last_retrieval)}</td>
              </tr>;
            })}
          </tbody></table></div>}
      </section>
      <p className="fine">{data.coverage_note} Coverage is measured from stored records and is not a claim of complete worldwide coverage. Refresh timestamps may be unavailable for older provider records.</p>
    </>}
  </main>;
}
