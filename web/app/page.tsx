"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import WorkspaceNav from "@/components/WorkspaceNav";
import AdSlot from "@/components/AdSlot";

type Fixture = {
  fixture_id?: string | number;
  date?: string;
  kickoff_time_local?: string;
  league?: string;
  country?: string;
  home_team?: string;
  away_team?: string;
  status?: string;
};
type Prediction = {
  prediction_id?: string;
  fixture_id?: string | number;
  home_team?: string;
  away_team?: string;
  competition?: string;
  fixture_date?: string;
  prediction_1x2?: string;
  p_home?: number;
  p_draw?: number;
  p_away?: number;
  p_over_2_5?: number;
  p_btts_yes?: number;
};
type Overview = { upcoming?: number; live?: number; competitions?: number; predictions?: number };

const markets = [
  { name: "Match result", detail: "Home win, draw and away win probabilities.", tag: "1X2" },
  { name: "Goals markets", detail: "Over and under goal lines with probability context.", tag: "O/U" },
  { name: "Both teams to score", detail: "Goal-scoring likelihood for both sides.", tag: "BTTS" },
  { name: "Double chance", detail: "Combined outcome probabilities.", tag: "DC" },
  { name: "Correct score", detail: "Scoreline distribution and leading scenarios.", tag: "CS" },
  { name: "Corners & cards", detail: "Statistical markets when sufficient match data exists.", tag: "STATS" },
];

function probability(value?: number) {
  if (typeof value !== "number" || !Number.isFinite(value)) return "—";
  return `${(value <= 1 ? value * 100 : value).toFixed(1)}%`;
}

function fixtureStatus(status?: string) {
  const value = (status ?? "").toUpperCase();
  if (["LIVE", "IN_PLAY", "1H", "2H", "HT", "ET", "P"].includes(value)) return "LIVE";
  if (["FT", "AET", "PEN"].includes(value)) return "FINISHED";
  return "UPCOMING";
}

export default function HomePage() {
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [predictions, setPredictions] = useState<Prediction[]>([]);
  const [overview, setOverview] = useState<Overview | null>(null);
  const [loading, setLoading] = useState(true);
  const [feedError, setFeedError] = useState("");

  useEffect(() => {
    let active = true;
    async function load() {
      const base = process.env.NEXT_PUBLIC_KFI_API_URL?.replace(/\\/$/, "");
      if (!base) {
        if (active) { setFeedError("The KFI data API has not been configured."); setLoading(false); }
        return;
      }
      try {
        const [fixtureResponse, predictionResponse, overviewResponse] = await Promise.all([
          fetch(`${base}/v1/fixtures?days=14&limit=6`),
          fetch(`${base}/v1/predictions?limit=6`),
          fetch(`${base}/v1/overview`),
        ]);
        const [fixtureData, predictionData, overviewData] = await Promise.all([
          fixtureResponse.ok ? fixtureResponse.json() : Promise.resolve({ items: [] }),
          predictionResponse.ok ? predictionResponse.json() : Promise.resolve({ items: [] }),
          overviewResponse.ok ? overviewResponse.json() : Promise.resolve(null),
        ]);
        if (active) {
          setFixtures(Array.isArray(fixtureData.items) ? fixtureData.items.slice(0, 4) : []);
          setPredictions(Array.isArray(predictionData.items) ? predictionData.items.slice(0, 3) : []);
          setOverview(overviewData);
          if (!fixtureResponse.ok && !predictionResponse.ok) setFeedError("Match feeds are temporarily unavailable. Please explore the full fixture and prediction centres.");
        }
      } catch {
        if (active) setFeedError("Unable to connect to the live KFI data feeds right now.");
      } finally {
        if (active) setLoading(false);
      }
    }
    void load();
    return () => { active = false; };
  }, []);

  return <main className="homePage">
    <WorkspaceNav />
    <section className="hero homeHero">
      <div className="eyebrow">STATISTICAL FOOTBALL INTELLIGENCE</div>
      <h1>See the match<br/><em>through the data.</em></h1>
      <p>Explore football fixtures, probability-led predictions and transparent model evaluation in one focused intelligence platform.</p>
      <div className="actions"><Link className="primary" href="/fixtures">Explore fixtures</Link><Link className="secondary" href="/predictions">Open prediction centre</Link></div>
      <div className="heroNote">Independent statistical analysis · Transparent evaluation · No guaranteed outcomes</div>
      <div className="heroSignal"><span className="signalDot" /> DATA-LED MATCH INTELLIGENCE <span>·</span> MULTI-MARKET ANALYSIS <span>·</span> MODEL TRANSPARENCY</div>
    </section>

    <section className="homeStats" aria-label="Current platform coverage">
      <div><strong>{typeof overview?.upcoming === "number" ? overview.upcoming.toLocaleString() : "—"}</strong><span>Upcoming fixtures</span></div>
      <div><strong>{typeof overview?.live === "number" ? overview.live.toLocaleString() : "—"}</strong><span>Live matches</span></div>
      <div><strong>{typeof overview?.competitions === "number" ? overview.competitions.toLocaleString() : "—"}</strong><span>Competitions covered</span></div>
      <div><strong>{typeof overview?.predictions === "number" ? overview.predictions.toLocaleString() : "—"}</strong><span>Published forecasts</span></div>
    </section>

    <AdSlot placement="homepage" />

    <section className="homeFeedSection">
      <div className="homeSectionHead"><div><div className="eyebrow">MATCH CENTRE</div><h2>What’s happening in football</h2><p>Fixtures and forecasts currently available in the KFI data catalogue.</p></div><Link href="/fixtures">All fixtures <span>↗</span></Link></div>
      {loading ? <div className="homeFeedState">Loading the latest match catalogue…</div> : feedError && fixtures.length === 0 && predictions.length === 0 ? <div className="homeFeedState">{feedError}</div> : <div className="homeMatchGrid">
        <div className="homeFeedPanel"><div className="homePanelHead"><div><span className="feedKicker">FIXTURE RADAR</span><h3>Upcoming fixtures</h3></div><Link href="/fixtures">View all →</Link></div>
          {fixtures.length === 0 ? <p className="homeEmpty">No upcoming fixtures are currently available.</p> : fixtures.map((fixture, index) => <article className="homeFixture" key={fixture.fixture_id ?? index}>
            <div className="homeFixtureMeta"><span>{fixture.country ?? "Football"} · {fixture.league ?? "Competition"}</span><b className={fixtureStatus(fixture.status) === "LIVE" ? "liveTag" : ""}>{fixtureStatus(fixture.status)}</b></div>
            <div className="homeFixtureTeams"><strong>{fixture.home_team ?? "Home"}</strong><span>VS</span><strong>{fixture.away_team ?? "Away"}</strong></div>
            <div className="homeFixtureDate">{fixture.date ?? "Date pending"}{fixture.kickoff_time_local ? ` · ${fixture.kickoff_time_local}` : ""}</div>
            {fixture.fixture_id != null && <Link className="homeMatchAction" href={`/matches/${encodeURIComponent(String(fixture.fixture_id))}`}>Match details →</Link>}
          </article>)}
        </div>
        <div className="homeFeedPanel"><div className="homePanelHead"><div><span className="feedKicker">MODEL OUTPUT</span><h3>Featured predictions</h3></div><Link href="/predictions">All predictions →</Link></div>
          {predictions.length === 0 ? <p className="homeEmpty">No published forecasts are currently available. Predictions appear when model outputs are ready.</p> : predictions.map((prediction, index) => <article className="homePrediction" key={prediction.prediction_id ?? prediction.fixture_id ?? index}>
            <div className="homePredictionMeta">{prediction.competition ?? "Football"} · {prediction.fixture_date ?? "Date pending"}</div>
            <h4>{prediction.home_team ?? "Home"} <span>vs</span> {prediction.away_team ?? "Away"}</h4>
            <div className="homeProbabilities"><div><span>HOME</span><strong>{probability(prediction.p_home)}</strong></div><div><span>DRAW</span><strong>{probability(prediction.p_draw)}</strong></div><div><span>AWAY</span><strong>{probability(prediction.p_away)}</strong></div></div>
            <div className="homePredictionFoot"><span>Over 2.5: {probability(prediction.p_over_2_5)}</span><span>BTTS: {probability(prediction.p_btts_yes)}</span></div>
            {prediction.fixture_id != null && <Link className="homeMatchAction" href={`/matches/${encodeURIComponent(String(prediction.fixture_id))}`}>Explore analysis →</Link>}
          </article>)}
        </div>
      </div>}
      <p className="homeDataNote">Figures and probabilities are displayed only when returned by the KFI data service. Missing values are not estimated or substituted.</p>
    </section>

    <section className="section homeToolkit" id="markets">
      <div className="eyebrow">THE KFI TOOLKIT</div><h2>One platform. Multiple perspectives.</h2>
      <p className="sectionLead">Move from fixture discovery to match-level analysis and historical model evaluation. Market availability depends on underlying data and model readiness.</p>
      <div className="marketGrid">{markets.map(m => <article className="market" key={m.name}><span>{m.tag}</span><h3>{m.name}</h3><p>{m.detail}</p></article>)}</div>
    </section>

    <section className="homeTrust">
      <div className="homeTrustCopy"><div className="eyebrow">BUILT AROUND TRANSPARENCY</div><h2>Understand the numbers behind every forecast.</h2><p>KFI separates model probabilities, historical evaluation and data coverage. Forecasts are estimates, not certainties, and performance is reported only where settled results are available.</p><div className="actions"><Link className="primary" href="/performance">Explore model performance</Link><Link className="secondary" href="/coverage">View data coverage</Link></div></div>
      <div className="trustPoints"><div><b>01</b><span><strong>Probability-led</strong>Understand the likelihoods behind each outcome.</span></div><div><b>02</b><span><strong>Performance-aware</strong>Review historical results, not marketing claims.</span></div><div><b>03</b><span><strong>Coverage-conscious</strong>See where data is available and where it is not.</span></div></div>
    </section>

    <section className="homePremium"><div><div className="eyebrow">TAKE YOUR ANALYSIS FURTHER</div><h2>More depth for serious match analysts.</h2><p>Explore advanced prediction tools and eligible subscriber features in the KFI premium workspace.</p></div><Link className="primary" href="/premium/predictions">Explore premium <span>↗</span></Link></section>

    <footer className="homeFooter"><div><Link className="brand" href="/">KFI<span>●</span></Link><p>Football intelligence built on data, probability and transparent evaluation.</p></div><div className="homeFooterLinks"><Link href="/fixtures">Fixtures</Link><Link href="/predictions">Predictions</Link><Link href="/performance">Performance</Link><Link href="/coverage">Coverage</Link><Link href="/account">Account</Link><Link href="/subscribe">Membership</Link></div><small>© {new Date().getFullYear()} Kyalo Football Intelligence · Statistical analysis, not guaranteed outcomes.</small></footer>
  </main>;
}
