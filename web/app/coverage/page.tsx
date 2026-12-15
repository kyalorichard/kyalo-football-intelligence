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
type CatalogueDataset = { season: string; competition_code: string; dataset_url: string; fixtures: number; status: "represented" | "no_fixture_records" | "loaded" | "missing" | "empty" | "download_failed" | "parse_failed"; latest_run_fixtures: number | null; error_type: string | null };
type CatalogueCoverageSummary = { provider: string; expected_datasets: number; represented_datasets: number; datasets_without_fixture_records: number; representation_pct: number | null };
type CatalogueStatusCounts = Record<"loaded" | "missing" | "empty" | "download_failed" | "parse_failed" | "represented" | "no_fixture_records", number>;
type ProviderHealth = { provider: string; runs: number; successful_runs: number; partial_runs: number; failed_runs: number; last_finished_at: string | null; latest_status: "success" | "partial" | "failed" | null; latest_error: string | null; age_hours: number | null; freshness_sla_hours: number; freshness_status: "fresh" | "stale" | "unknown"; alert_status: "healthy" | "warning" | "critical" | "unknown"; alert_reasons: string[] };
type MissingData = { fixtures: number; missing_season: number; missing_country: number; missing_competition: number; missing_home_team: number; missing_away_team: number; missing_date: number; missing_source: number };
type HistoricalSeason = { season: string; expected_datasets: number; represented_datasets: number; stored_fixtures: number; loaded: number; missing: number; empty: number; download_failed: number; parse_failed: number; representation_pct: number | null; status: "complete" | "partial" | "no_records"; datasets: Array<{ competition_code: string; status: string; stored_fixtures: number; latest_run_fixtures: number | null; error_type: string | null }> };
type HistoricalCompleteness = { seasons: HistoricalSeason[]; summary: { expected_datasets: number; represented_datasets: number; unrepresented_datasets: number; representation_pct: number | null; seasons_complete: number; seasons_partial: number; seasons_without_records: number }; note: string };
type ReconciliationQuality = { fixtures: number; multi_source_fixtures: number; reconciled_multi_source: number; score_conflicts: number; conflict_rate_pct: number | null };
type Coverage = { historical_completeness: HistoricalCompleteness; reconciliation_quality: ReconciliationQuality; summary: Summary; countries: Country[]; competitions: Competition[]; sources: Source[]; season_coverage: SeasonCoverage[]; catalogue_coverage: CatalogueDataset[]; catalogue_coverage_summary: CatalogueCoverageSummary; catalogue_status_counts?: CatalogueStatusCounts; catalogue_coverage_note: string; catalogue_configuration_status: "valid" | "invalid"; catalogue_configuration_error: string | null; provider_health: ProviderHealth[]; provider_health_available: boolean; provider_freshness_threshold_hours: number; missing_data: MissingData; coverage_note: string };

const apiBase = () => process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/, "");
const number = (value: number) => value.toLocaleString();
const dateTime = (value: string | null) => value ? new Date(value).toLocaleString() : "Not recorded";
const pctCompleteness = (total: number, missing: number) => `${(((total - missing) / total) * 100).toFixed(1)}%`;

export default function CoveragePage() {
  const [data, setData] = useState<Coverage | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [countryFilter, setCountryFilter] = useState("");
  const [query, setQuery] = useState("");
  const [catalogueQuery, setCatalogueQuery] = useState("");
  const [catalogueSeasonFilter, setCatalogueSeasonFilter] = useState("");
  const [catalogueStatusFilter, setCatalogueStatusFilter] = useState("");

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
  const catalogueRows = (data?.catalogue_coverage ?? []).filter((item) =>
    (!catalogueSeasonFilter || item.season === catalogueSeasonFilter) &&
    (!catalogueStatusFilter || item.status === catalogueStatusFilter) &&
    (!catalogueQuery.trim() || `${item.season} ${item.competition_code}`.toLowerCase().includes(catalogueQuery.trim().toLowerCase()))
  );
  const catalogueSeasons = [...new Set((data?.catalogue_coverage ?? []).map((item) => item.season))].sort();
  const countries = data?.countries ?? [];
  const seasonsFor = (country: string, competition: string) =>
    (data?.season_coverage ?? []).filter((item) => item.country === country && item.competition === competition);

  const operationalAlerts = [
    ...(data?.provider_health ?? []).flatMap((provider) => provider.alert_reasons.map((reason) => ({
      key: `provider:${provider.provider}:${reason}`,
      severity: provider.alert_status === "critical" ? "critical" : "warning",
      area: provider.provider,
      issue: reason.replaceAll("_", " "),
      evidence: provider.latest_error ?? (provider.age_hours !== null ? `Last run age: ${provider.age_hours}h; SLA: ${provider.freshness_sla_hours}h` : "Provider run evidence is incomplete"),
    }))),
    ...(data?.catalogue_coverage ?? []).filter((dataset) => ["missing", "empty", "download_failed", "parse_failed", "no_fixture_records"].includes(dataset.status)).map((dataset) => ({
      key: `dataset:${dataset.dataset_url}`,
      severity: ["download_failed", "parse_failed"].includes(dataset.status) ? "critical" : "warning",
      area: `${dataset.season} · ${dataset.competition_code}`,
      issue: dataset.status.replaceAll("_", " "),
      evidence: dataset.error_type ?? (dataset.latest_run_fixtures === null ? "No latest-run outcome recorded" : `${dataset.latest_run_fixtures} fixtures in latest run; ${dataset.fixtures} stored with source provenance`),
    })),
    ...(data && data.reconciliation_quality.score_conflicts > 0 ? [{
      key: "reconciliation:score-conflicts", severity: "warning", area: "Cross-provider reconciliation",
      issue: "completed-score conflicts require review",
      evidence: `${number(data.reconciliation_quality.score_conflicts)} conflicts among ${number(data.reconciliation_quality.multi_source_fixtures)} multi-source fixtures`,
    }] : []),
    ...(data && data.missing_data.fixtures > 0 && data.missing_data.missing_source > 0 ? [{
      key: "quality:missing-source", severity: "warning", area: "Fixture metadata",
      issue: "provider attribution missing",
      evidence: `${number(data.missing_data.missing_source)} of ${number(data.missing_data.fixtures)} records lack source attribution`,
    }] : []),
  ];
  const criticalAlertCount = operationalAlerts.filter((alert) => alert.severity === "critical").length;
  const warningAlertCount = operationalAlerts.filter((alert) => alert.severity === "warning").length;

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
        <div className="eyebrow">PROVIDER OPERATIONS</div><h3>Provider freshness and ingestion health</h3><p className="coverageMuted">Default freshness threshold: {data.provider_freshness_threshold_hours} hours. A provider-specific SLA overrides this value when configured by the API operator.</p>
        {!data.provider_health_available ? <p className="coverageMuted">Provider run telemetry is not yet available in the connected database. This is different from a provider reporting healthy.</p> :
          data.provider_health.length === 0 ? <p className="coverageMuted">No provider runs have been recorded yet.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Provider</th><th>Health</th><th>Last run</th><th>Freshness</th><th>Latest status</th><th>Successful</th><th>Partial</th><th>Failed</th><th>Latest error</th></tr></thead><tbody>
            {data.provider_health.map((provider) => <tr key={provider.provider}>
              <td>{provider.provider}</td><td>{provider.alert_status}{provider.alert_reasons.length ? ` · ${provider.alert_reasons.join(", ")}` : ""}</td>
              <td>{dateTime(provider.last_finished_at)}</td>
              <td>{provider.freshness_status} · SLA {provider.freshness_sla_hours}h{provider.age_hours !== null ? ` · age ${provider.age_hours}h` : ""}</td>
              <td>{provider.latest_status ?? "Not recorded"}</td><td>{number(provider.successful_runs)}</td>
              <td>{number(provider.partial_runs)}</td><td>{number(provider.failed_runs)}</td>
              <td>{provider.latest_error ?? "None on latest run"}</td>
            </tr>)}
          </tbody></table></div>}
        <p className="coverageMuted">Run totals are cumulative records in the operational telemetry table; they are not live provider availability checks. Critical indicates the latest run failed; warning indicates a partial run or stale data.</p>
      </section>

      <section className="coveragePanel">
        <div className="coveragePanelHead"><div><div className="eyebrow">OPERATIONS ATTENTION QUEUE</div><h3>Coverage and data-quality alerts</h3></div><span className="coverageMuted">{number(operationalAlerts.length)} open signals</span></div>
        <p className="coverageMuted">Derived from recorded provider runs, catalogue import outcomes and reconciliation diagnostics. These are dashboard alerts only; they do not imply that an external notification has been delivered.</p>
        <div className="coverageFreshness">
          <div><small>Critical signals</small><strong>{number(criticalAlertCount)}</strong></div>
          <div><small>Warnings</small><strong>{number(warningAlertCount)}</strong></div>
          <div><small>Providers reporting issues</small><strong>{number((data.provider_health ?? []).filter((provider) => provider.alert_status === "critical" || provider.alert_status === "warning").length)}</strong></div>
          <div><small>Score conflicts</small><strong>{number(data.reconciliation_quality.score_conflicts)}</strong></div>
        </div>
        {operationalAlerts.length === 0 ? <p className="coverageMuted">No actionable issues are present in the currently recorded coverage diagnostics. Unknown or unrecorded provider health is not treated as healthy.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Severity</th><th>Source / dataset</th><th>Issue</th><th>Evidence</th></tr></thead><tbody>
            {operationalAlerts.map((alert) => <tr key={alert.key}>
              <td>{alert.severity.toUpperCase()}</td><td>{alert.area}</td><td>{alert.issue}</td><td>{alert.evidence}</td>
            </tr>)}
          </tbody></table></div>}
      </section>

      <section className="coveragePanel">
        <div className="eyebrow">DATA QUALITY</div><h3>Missing metadata diagnostics</h3>
        <p className="coverageMuted">Counts show records with missing fields in the current fixture catalogue. They are not estimates of missing matches from a competition.</p>
        <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Metadata field</th><th>Records missing</th><th>Completeness</th></tr></thead><tbody>
          {([
            ["Season", data.missing_data.missing_season], ["Country", data.missing_data.missing_country],
            ["Competition", data.missing_data.missing_competition], ["Home team", data.missing_data.missing_home_team],
            ["Away team", data.missing_data.missing_away_team], ["Fixture date", data.missing_data.missing_date],
            ["Provider attribution", data.missing_data.missing_source],
          ] as Array<[string, number]>).map(([field, missing]) => <tr key={field}>
            <td>{field}</td><td>{number(missing)}</td>
            <td>{data.missing_data.fixtures ? pctCompleteness(data.missing_data.fixtures, missing) : "—"}</td>
          </tr>)}
        </tbody></table></div>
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
        <div className="coveragePanelHead"><div><div className="eyebrow">HISTORICAL CATALOGUE AUDIT</div><h3>Expected season datasets</h3></div><span className="coverageMuted">{number(data.catalogue_coverage_summary.represented_datasets)} / {number(data.catalogue_coverage_summary.expected_datasets)} represented</span></div>
        <div className="coverageFreshness">
          <div><small>Configured datasets</small><strong>{number(data.catalogue_coverage_summary.expected_datasets)}</strong></div>
          <div><small>With stored fixture records</small><strong>{number(data.catalogue_coverage_summary.represented_datasets)}</strong></div>
          <div><small>Without stored fixture records</small><strong>{number(data.catalogue_coverage_summary.datasets_without_fixture_records)}</strong></div>
          <div><small>Dataset representation</small><strong>{data.catalogue_coverage_summary.representation_pct === null ? "—" : `${data.catalogue_coverage_summary.representation_pct.toFixed(1)}%`}</strong></div>
        </div>
        <p className="coverageMuted">{data.catalogue_coverage_note}</p>
        <div className="coverageFilters">
          <input value={catalogueQuery} onChange={(event) => setCatalogueQuery(event.target.value)} placeholder="Search season or dataset code…" aria-label="Search season or dataset code"/>
          <select value={catalogueSeasonFilter} onChange={(event) => setCatalogueSeasonFilter(event.target.value)} aria-label="Filter catalogue by season">
            <option value="">All seasons</option>{catalogueSeasons.map((season) => <option key={season} value={season}>{season}</option>)}
          </select>
          <select value={catalogueStatusFilter} onChange={(event) => setCatalogueStatusFilter(event.target.value)} aria-label="Filter catalogue by import outcome">
            <option value="">All outcomes</option>
            {["loaded", "missing", "empty", "download_failed", "parse_failed", "represented", "no_fixture_records"].map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}
          </select>
        </div>
        <div className="coverageFreshness">
          {(["loaded", "missing", "empty", "download_failed", "parse_failed"] as const).map((status) =>
            <div key={status}><small>{status.replaceAll("_", " ")}</small><strong>{number(data.catalogue_status_counts?.[status] ?? 0)}</strong></div>
          )}
        </div>
        {data.catalogue_coverage.length === 0 ? <p className="coverageMuted">No expected OpenFootball datasets are configured.</p> :
          catalogueRows.length === 0 ? <p className="coverageMuted">No datasets match these filters.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Season</th><th>Dataset</th><th>Stored fixtures</th><th>Latest import outcome</th><th>Fixtures in latest import</th></tr></thead><tbody>
            {catalogueRows.map((dataset) => <tr key={dataset.dataset_url}>
              <td>{dataset.season}</td><td>{dataset.competition_code}</td><td>{number(dataset.fixtures)}</td>
              <td>{dataset.status.replaceAll("_", " ")}{dataset.error_type ? ` · ${dataset.error_type}` : ""}</td>
              <td>{dataset.latest_run_fixtures === null ? "Not recorded" : number(dataset.latest_run_fixtures)}</td>
            </tr>)}
          </tbody></table></div>}
      </section>

      <section className="coveragePanel">
        <div className="eyebrow">SEASON COMPLETENESS MATRIX</div><h3>Historical coverage by season</h3>
        <div className="coverageFreshness">
          <div><small>Expected datasets</small><strong>{number(data.historical_completeness.summary.expected_datasets)}</strong></div>
          <div><small>Represented datasets</small><strong>{number(data.historical_completeness.summary.represented_datasets)}</strong></div>
          <div><small>Partial seasons</small><strong>{number(data.historical_completeness.summary.seasons_partial)}</strong></div>
          <div><small>Seasons without records</small><strong>{number(data.historical_completeness.summary.seasons_without_records)}</strong></div>
        </div>
        <p className="coverageMuted">{data.historical_completeness.note}</p>
        {data.historical_completeness.seasons.length === 0 ? <p className="coverageMuted">No season inventory is configured.</p> :
          <div className="coverageTableWrap"><table className="coverageTable"><thead><tr><th>Season</th><th>Status</th><th>Datasets represented</th><th>Expected</th><th>Representation</th><th>Stored fixtures</th><th>Missing</th><th>Empty</th><th>Download errors</th><th>Parse errors</th></tr></thead><tbody>
            {data.historical_completeness.seasons.map((season) => <tr key={season.season}>
              <td>{season.season}</td><td>{season.status.replaceAll("_", " ")}</td>
              <td>{number(season.represented_datasets)}</td><td>{number(season.expected_datasets)}</td>
              <td>{season.representation_pct === null ? "—" : `${season.representation_pct.toFixed(1)}%`}</td>
              <td>{number(season.stored_fixtures)}</td><td>{number(season.missing)}</td>
              <td>{number(season.empty)}</td><td>{number(season.download_failed)}</td><td>{number(season.parse_failed)}</td>
            </tr>)}
          </tbody></table></div>}
      </section>

      <section className="coveragePanel">
        <div className="eyebrow">CROSS-PROVIDER RECONCILIATION</div><h3>Fixture identity and score agreement</h3>
        <p className="coverageMuted">Matches are grouped by canonical match key. Conflicting completed scores are flagged for review; the ingestion precedence rule is retained but disagreement is no longer hidden.</p>
        <div className="coverageFreshness">
          <div><small>Fixtures with multiple providers</small><strong>{number(data.reconciliation_quality.multi_source_fixtures)}</strong></div>
          <div><small>Multi-source reconciled scores</small><strong>{number(data.reconciliation_quality.reconciled_multi_source)}</strong></div>
          <div><small>Score conflicts</small><strong>{number(data.reconciliation_quality.score_conflicts)}</strong></div>
          <div><small>Conflict rate</small><strong>{data.reconciliation_quality.conflict_rate_pct === null ? "—" : `${data.reconciliation_quality.conflict_rate_pct.toFixed(2)}%`}</strong></div>
        </div>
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
