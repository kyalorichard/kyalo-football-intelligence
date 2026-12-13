"use client";
import { useEffect, useState } from "react";
import { supabaseBrowser } from "@/lib/supabase";
import AdSlot from "@/components/AdSlot";
type Fixture = { fixture_id?: string | number; date?: string; kickoff_time_local?: string; league?: string; country?: string; home_team?: string; away_team?: string };
type Overview = { fixtures: number; upcoming: number; live: number; competitions: number; predictions: number };
type Account = { email?: string; subscription?: { plan?: string; status?: string; current_period_end?: string } };
export default function DashboardPage() {
  const [account,setAccount]=useState<Account|null>(null),[overview,setOverview]=useState<Overview|null>(null),[fixtures,setFixtures]=useState<Fixture[]>([]),[error,setError]=useState("");
  useEffect(()=>{let active=true;async function load(){try{
    const {data,error:authError}=await supabaseBrowser().auth.getSession();if(authError)throw authError;
    const token=data.session?.access_token;if(!token){window.location.assign("/login");return}
    const base=process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\/$/,"");if(!base)throw new Error("The KFI data API has not been configured.");
    const headers={Authorization:`Bearer ${token}`};
    const [a,o,f]=await Promise.all([fetch(`${base}/v1/account`,{headers}),fetch(`${base}/v1/overview`),fetch(`${base}/v1/fixtures?days=14&limit=6`)]);
    if(!a.ok)throw new Error("Unable to load your KFI account.");
    const [ad,od,fd]=await Promise.all([a.json(),o.json(),f.json()]);
    if(active){setAccount(ad);if(o.ok)setOverview(od);if(f.ok)setFixtures(Array.isArray(fd.items)?fd.items:[])}
  }catch(e){if(active)setError(e instanceof Error?e.message:"Unable to load the dashboard.")}}
  void load();return()=>{active=false}},[]);
  const metrics=[["Upcoming fixtures",overview?.upcoming],["Live matches",overview?.live],["Competitions",overview?.competitions],["Published forecasts",overview?.predictions]] as const;
  return <main className="section pageSection dashboardPage">
    <nav className="dashboardNav"><a className="brand" href="/">KFI<span>●</span></a><div><a href="/dashboard">Overview</a><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/premium/predictions">Advanced analysis</a><a href="/coverage">Coverage</a><a href="/performance">Performance</a><a href="/account">Membership</a></div></nav>
    <div className="eyebrow">YOUR KFI WORKSPACE</div><h2>Good to have you back.</h2>
    <p className="sectionLead">{account?.email?`Signed in as ${account.email}`:"Your football intelligence workspace, all in one place."}</p>
    {error&&<div className="error" role="alert">{error}</div>}
    <div className="dashboardMetrics">{metrics.map(([label,value])=><article className="dashboardMetric" key={label}><small>{label}</small><strong>{typeof value==="number"?value.toLocaleString():"—"}</strong></article>)}</div>
    <AdSlot placement="dashboard" />
    <section className="dashboardSection"><div className="dashboardSectionHead"><div><div className="eyebrow">COMING UP</div><h3>Fixtures to explore</h3></div><a href="/fixtures">View all fixtures →</a></div>
      {fixtures.length===0?<div className="empty"><p>Upcoming fixtures will appear here when they are available in the KFI catalogue.</p><a className="matchLink" href="/coverage">Check data coverage →</a></div>:<div className="fixtureList">{fixtures.map((f,i)=><article className="fixtureCard" key={f.fixture_id??i}><div className="fixtureMeta"><span>{f.country??"Football"} · {f.league??"Competition"}</span><b>{f.date??"Date pending"}</b></div><div className="fixtureTeams"><strong>{f.home_team??"Home"}</strong><span>VS</span><strong>{f.away_team??"Away"}</strong></div>{f.kickoff_time_local&&<div className="fixtureDate">{f.kickoff_time_local}</div>}</article>)}</div>}
    </section>
    <section className="dashboardSection"><div className="dashboardSectionHead"><div><div className="eyebrow">QUICK ACCESS</div><h3>Explore KFI</h3></div></div>
      <div className="dashboardQuickLinks">
        <a href="/predictions"><strong>Prediction centre</strong><span>Review available 1X2, goals and BTTS forecasts.</span></a>
        <a href="/fixtures"><strong>Fixture explorer</strong><span>Find matches by competition, country, date and team.</span></a>
        <a href="/premium/predictions"><strong>Advanced analysis</strong><span>Access eligible subscriber-only match intelligence.</span></a>
        <a href="/performance"><strong>Model performance</strong><span>Review historical forecasts reconciled with results.</span></a>
        <a href="/coverage"><strong>Data coverage</strong><span>Inspect competitions and seasons currently represented.</span></a>
        <a href="/account"><strong>Membership & account</strong><span>Review your plan and account details.</span></a>
      </div>
    </section>
    <p className="fine">Forecasts are probabilistic estimates, not guaranteed outcomes. Fixture coverage reflects records currently available to KFI.</p>
  </main>;
}