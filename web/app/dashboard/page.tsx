"use client";

import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";

type Fixture = { fixture_id?: string | number; date?: string; kickoff_time_local?: string; league?: string; country?: string; home_team?: string; away_team?: string };
type Overview = { fixtures: number; upcoming: number; live: number; competitions: number; predictions: number };
type Account = { email?: string; subscription?: { plan?: string; status?: string; current_period_end?: string } };

export default function DashboardPage() {
  const [account, setAccount] = useState<Account | null>(null);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [error, setError] = useState("");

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
        const headers = { Authorization: `Bearer ${token}` };
        const [a, o, f] = await Promise.all([
          fetch(`${base}/v1/account`, { headers }),
          fetch(`${base}/v1/overview`),
          fetch(`${base}/v1/fixtures?days=14&limit=6`),
        ]);
        if (!a.ok) throw new Error("Unable to load your KFI account.");
        const [accountData, overviewData, fixtureData] = await Promise.all([a.json(), o.json(), f.json()]);
        if (active) {
          setAccount(accountData);
          if (o.ok) setOverview(overviewData);
          if (f.ok) setFixtures(Array.isArray(fixtureData.items) ? fixtureData.items : []);
        }
      } catch (e) {
        if (active) setError(e instanceof Error ? e.message : "Unable to load the dashboard.");
      }
    }
    void load();
    return () => { active = false; };
  }, []);

  return <main className="section pageSection dashboardPage">
    <nav className="dashboardNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/fixtures">Fixtures</a><a href="/coverage">Coverage</a><a href="/predictions">Predictions</a><a href="/premium/predictions">Advanced analysis</a><a href="/performance">Performance</a><a href="/account">Membership</a></div></nav>
    <div className="eyebrow">YOUR KFI WORKSPACE</div>
    <h2>Football intelligence dashboard</h2>
    <p className="sectionLead">{account?.email ? `Welcome back, ${account.email}.` : "Your match intelligence at a glance."}</p>
    {error && <div className="error">{error}</div>}
    <div className="dashboardMetrics">
      {[
        ["Upcoming fixtures", overview?.upcoming],
        ["Live matches", overview?.live],
        ["Competitions", overview?.competitions],
        ["Published forecasts", overview?.predictions],
      ].map(([label, value]) => <article className="dashboardMetric" key={String(label)}><small>{label}</small><strong>{typeof value === "number" ? value.toLocaleString() : "—"}</strong></article>)}
    </div>
    <section className="dashboardSection">
      <div className="dashboardSectionHead"><div><div className="eyebrow">NEXT 14 DAYS</div><h3>Upcoming fixtures</h3></div><a href="/fixtures">Explore all fixtures →</a></div>
      {fixtures.length === 0 ? <div className="empty"><p>Fixture data will appear here when the KFI catalogue is connected and populated.</p></div> :
        <div className="fixtureList">{fixtures.map((f, i) => <article className="fixtureCard" key={f.fixture_id ?? i}>
          <div className="fixtureMeta"><span>{f.country ?? "Football"} · {f.league ?? "Competition"}</span><b>{f.date ?? "Date pending"}</b></div>
          <div className="fixtureTeams"><strong>{f.home_team ?? "Home"}</strong><span>vs</span><strong>{f.away_team ?? "Away"}</strong></div>
          {f.kickoff_time_local && <div className="fixtureDate">{f.kickoff_time_local}</div>}
        </article>)}</div>}
    </section>
    <section className="dashboardQuickLinks">
      <a href="/predictions"><strong>Prediction centre</strong><span>Compare 1X2, goals and BTTS probabilities.</span></a>
      <a href="/fixtures"><strong>Global fixture explorer</strong><span>Find matches by competition, country, date and team.</span></a>
      <a href="/premium/predictions"><strong>Advanced prediction centre</strong><span>Subscriber markets: double chance, scorelines, corners and cards.</span></a>
      <a href="/performance"><strong>Model performance</strong><span>Review evaluated historical prediction results.</span></a>
      <a href="/account"><strong>Your membership</strong><span>Review your current plan and account status.</span></a>
    </section>
    <p className="fine">Forecasts are probabilistic estimates, not guaranteed outcomes. Fixture coverage reflects the available data sources.</p>
  </main>;
}
