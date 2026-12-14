"use client";

import Link from "next/link";
import WorkspaceNav from "@/components/WorkspaceNav";
import { useCallback, useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";
import AdSlot from "@/components/AdSlot";

type Fixture = { fixture_id?: string | number; date?: string; kickoff_time_local?: string; league?: string; country?: string; home_team?: string; away_team?: string; status?: string };
type Prediction = { prediction_id?: string; fixture_id?: string | number; home_team?: string; away_team?: string; competition?: string; fixture_date?: string; prediction_1x2?: string; p_home?: number; p_draw?: number; p_away?: number; };
type Overview = { fixtures?: number; upcoming?: number; live?: number; competitions?: number; predictions?: number };
type Account = { email?: string; subscription?: { plan?: string; status?: string; current_period_end?: string } };

function pct(value?: number) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${(value <= 1 ? value * 100 : value).toFixed(1)}%`;
}
function statusLabel(status?: string) {
  const value = (status ?? "").toUpperCase();
  if (["LIVE", "IN_PLAY", "1H", "2H", "HT", "ET", "P"].includes(value)) return "LIVE";
  if (["FT", "AET", "PEN"].includes(value)) return "FINISHED";
  return "UPCOMING";
}

export default function DashboardPage() {
  const [account, setAccount] = useState<Account | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [predictions, setPredictions] = useState<Prediction[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [accountError, setAccountError] = useState("");
  const [lastUpdated, setLastUpdated] = useState<string | null>(null);

  const loadWorkspace = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    else setLoading(true);
    setError("");
    setAccountError("");
    try {
      const { data, error: authError } = await supabaseBrowser().auth.getSession();
      if (authError) throw authError;
      const token = data.session?.access_token;
      if (!token) {
        window.location.assign("/login");
        return;
      }
      const configuredBase = process.env.NEXT_PUBLIC_KFI_API_URL ?? "";
      const base = configuredBase.endsWith("/") ? configuredBase.slice(0, -1) : configuredBase;
      if (!base) throw new Error("The KFI data API has not been configured.");

      const responses = await Promise.allSettled([
        fetch(`${base}/v1/account`, { headers: { Authorization: `Bearer ${token}` } }),
        fetch(`${base}/v1/overview`),
        fetch(`${base}/v1/fixtures?days=14&limit=6`),
        fetch(`${base}/v1/predictions?limit=4`),
      ]);

      const readPayload = async (
        result: PromiseSettledResult<Response>,
        label: string,
        isAccount = false,
      ): Promise<Record<string, unknown> | null> => {
        if (result.status === "rejected" || !result.value.ok) {
          if (isAccount) setAccountError("Your account details could not be refreshed.");
          else setError((current) => current || `Some workspace data is temporarily unavailable (${label}).`);
          return null;
        }
        try {
          const body: unknown = await result.value.json();
          if (!body || typeof body !== "object" || Array.isArray(body)) throw new Error("Invalid response");
          return body as Record<string, unknown>;
        } catch {
          if (isAccount) setAccountError("Your account details could not be refreshed.");
          else setError((current) => current || `The ${label} response could not be read.`);
          return null;
        }
      };

      const [accountData, overviewData, fixtureData, predictionData] = await Promise.all([
        readPayload(responses[0], "account", true),
        readPayload(responses[1], "overview metrics"),
        readPayload(responses[2], "upcoming fixtures"),
        readPayload(responses[3], "published forecasts"),
      ]);

      if (accountData) setAccount(accountData as Account);
      if (overviewData) setOverview(overviewData as Overview);
      if (fixtureData) setFixtures(Array.isArray(fixtureData.items) ? (fixtureData.items as Fixture[]).slice(0, 5) : []);
      if (predictionData) setPredictions(Array.isArray(predictionData.items) ? (predictionData.items as Prediction[]).slice(0, 4) : []);
      setLastUpdated(new Date().toISOString());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Unable to load your workspace.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    void loadWorkspace();
  }, [loadWorkspace]);

  const metrics = [
    { label: "Upcoming fixtures", value: overview?.upcoming, href: "/fixtures", icon: "◷" },
    { label: "Live matches", value: overview?.live, href: "/fixtures", icon: "●" },
    { label: "Competitions", value: overview?.competitions, href: "/coverage", icon: "▦" },
    { label: "Published forecasts", value: overview?.predictions, href: "/predictions", icon: "⌁" },
  ];
  const plan = account?.subscription?.plan ?? "Free";
  const subscriptionStatus = account?.subscription?.status;

  return <main className="section pageSection dashboardPage">
    <WorkspaceNav />
    <section className="workspaceWelcome">
      <div><div className="eyebrow">PERSONAL INTELLIGENCE WORKSPACE</div><h1>Your football command centre.</h1><p>{account?.email ? `Welcome back, ${account.email}.` : "Your fixtures, predictions and model intelligence in one place."}</p></div>
      <div className="workspacePlan"><span>YOUR MEMBERSHIP</span><strong>{plan}</strong><small>{subscriptionStatus ? `Status: ${subscriptionStatus}` : "Manage your access and preferences"}</small><Link href="/account">Manage account →</Link></div>
    </section>
    <div className="workspaceStatusBar"><span>{lastUpdated ? `Last refreshed ${new Date(lastUpdated).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}` : "Workspace data updates when you refresh."}</span><button type="button" className="workspaceRefresh" onClick={() => void loadWorkspace(true)} disabled={loading || refreshing}>{refreshing ? "Refreshing…" : "Refresh data"}</button></div>
    {error && <div className="error" role="status">{error}</div>}
    {accountError && <div className="error" role="status">{accountError} Your match and prediction data can still be viewed.</div>}
    <section className="workspaceMetricGrid" aria-label="Platform overview">
      {metrics.map(metric => <Link className="workspaceMetric" href={metric.href} key={metric.label}><span className="workspaceMetricIcon">{metric.icon}</span><small>{metric.label}</small><strong>{typeof metric.value === "number" ? metric.value.toLocaleString() : "—"}</strong><span className="workspaceMetricLink">Explore →</span></Link>)}
    </section>
    <AdSlot placement="dashboard" />

    <section className="workspaceSection">
      <div className="workspaceSectionHead"><div><div className="eyebrow">YOUR MATCH RADAR</div><h2>Fixtures coming up</h2><p>Matches currently available in the KFI catalogue.</p></div><Link href="/fixtures">Open fixture explorer →</Link></div>
      {loading ? <div className="workspaceEmpty">Loading your match radar…</div> : fixtures.length === 0 ? <div className="workspaceEmpty"><strong>No fixtures to display yet</strong><span>When upcoming matches are available, they will appear here.</span><Link href="/coverage">Review data coverage →</Link></div> : <div className="workspaceFixtureGrid">{fixtures.map((fixture, index) => <article className="workspaceFixture" key={fixture.fixture_id ?? index}>
        <div className="workspaceFixtureTop"><span>{fixture.country ?? "Football"} · {fixture.league ?? "Competition"}</span><b className={statusLabel(fixture.status) === "LIVE" ? "workspaceLive" : ""}>{statusLabel(fixture.status)}</b></div>
        <div className="workspaceFixtureTeams"><strong>{fixture.home_team ?? "Home"}</strong><span>VS</span><strong>{fixture.away_team ?? "Away"}</strong></div>
        <div className="workspaceFixtureDate">{fixture.date ?? "Date pending"}{fixture.kickoff_time_local ? ` · ${fixture.kickoff_time_local}` : ""}</div>
        {fixture.fixture_id != null && <Link href={`/matches/${encodeURIComponent(String(fixture.fixture_id))}`}>Open match analysis →</Link>}
      </article>)}</div>}
    </section>

    <section className="workspaceSection">
      <div className="workspaceSectionHead"><div><div className="eyebrow">MODEL INTELLIGENCE</div><h2>Latest predictions</h2><p>Review the latest published probabilities and open the full analysis.</p></div><Link href="/predictions">Prediction centre →</Link></div>
      {loading ? <div className="workspaceEmpty">Loading published forecasts…</div> : predictions.length === 0 ? <div className="workspaceEmpty"><strong>No published forecasts available</strong><span>Forecasts will appear when model outputs are ready.</span><Link href="/predictions">Visit prediction centre →</Link></div> : <div className="workspacePredictionGrid">{predictions.map((prediction, index) => <article className="workspacePrediction" key={prediction.prediction_id ?? prediction.fixture_id ?? index}>
        <small>{prediction.competition ?? "Football"} · {prediction.fixture_date ?? "Date pending"}</small>
        <h3>{prediction.home_team ?? "Home"} <span>vs</span> {prediction.away_team ?? "Away"}</h3>
        <div className="workspaceProbabilityGrid"><div><span>HOME</span><strong>{pct(prediction.p_home)}</strong></div><div><span>DRAW</span><strong>{pct(prediction.p_draw)}</strong></div><div><span>AWAY</span><strong>{pct(prediction.p_away)}</strong></div></div>
        <p>{prediction.prediction_1x2 ? `Model outlook: ${prediction.prediction_1x2}` : "1X2 probabilities from the current model output."}</p>
        {prediction.fixture_id != null && <Link href={`/matches/${encodeURIComponent(String(prediction.fixture_id))}`}>View match →</Link>}
      </article>)}</div>}
    </section>

    <section className="workspaceSection workspaceToolsSection">
      <div className="workspaceSectionHead"><div><div className="eyebrow">WORKSPACE TOOLS</div><h2>Go deeper with KFI</h2><p>Move from match discovery to model evaluation and account management.</p></div></div>
      <div className="workspaceToolGrid">
        <Link href="/fixtures"><b>01</b><strong>Fixture explorer</strong><span>Search by date, team, competition and country.</span></Link>
        <Link href="/predictions"><b>02</b><strong>Prediction centre</strong><span>Filter forecasts by available prediction markets.</span></Link>
        <Link href="/premium/predictions"><b>03</b><strong>Advanced analysis</strong><span>Explore eligible premium prediction features.</span></Link>
        <Link href="/performance"><b>04</b><strong>Model performance</strong><span>Review historical forecasts against settled results.</span></Link>
        <Link href="/coverage"><b>05</b><strong>Data coverage</strong><span>Inspect competitions and seasons represented.</span></Link>
        <Link href="/account"><b>06</b><strong>Account & membership</strong><span>Manage your plan and account details.</span></Link>
        <Link href="/account/preferences"><b>07</b><strong>My teams & alerts</strong><span>Save teams and competitions and configure match updates.</span></Link>
      </div>
    </section>
    <p className="fine">Forecasts are probabilistic estimates, not guaranteed outcomes. Counts and probabilities are shown only when supplied by KFI data services.</p>
  </main>;
}
