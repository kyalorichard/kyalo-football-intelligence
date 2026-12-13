import AdSlot from "@/components/AdSlot";

const markets = [
  { name: "Match result", detail: "Home win, draw and away win probabilities.", tag: "1X2" },
  { name: "Goals markets", detail: "Over and under goal lines with probability context.", tag: "O/U" },
  { name: "Both teams to score", detail: "Goal-scoring likelihood for both sides.", tag: "BTTS" },
  { name: "Double chance", detail: "Combined outcome probabilities.", tag: "DC" },
  { name: "Correct score", detail: "Scoreline distribution and leading scenarios.", tag: "CS" },
  { name: "Corners & cards", detail: "Statistical markets when sufficient match data exists.", tag: "STATS" },
];

export default function HomePage() {
  return <main>
    <nav className="nav">
      <a className="brand" href="/">KFI<span>●</span></a>
      <div className="navLinks"><a href="/fixtures">Fixtures</a><a href="/predictions">Predictions</a><a href="/coverage">Coverage</a><a href="/performance">Performance</a><a href="#markets">Markets</a></div>
      <div className="navActions"><a className="login" href="/login">Sign in</a><a className="login" href="/signup">Get started</a></div>
    </nav>
    <section className="hero">
      <div className="eyebrow">STATISTICAL FOOTBALL INTELLIGENCE</div>
      <h1>See the match<br/><em>through the data.</em></h1>
      <p>Explore football fixtures, probability-led predictions and transparent model evaluation in one focused intelligence platform.</p>
      <div className="actions"><a className="primary" href="/fixtures">Explore fixtures</a><a className="secondary" href="/predictions">Open prediction centre</a></div>
      <div className="heroNote">Independent statistical analysis · Transparent evaluation · No guaranteed outcomes</div>
    </section>
    <AdSlot placement="homepage" />
    <section className="metrics" aria-label="Platform capabilities">
      <div><strong>Fixture intelligence</strong><span>Search matches by date, team and competition</span></div>
      <div><strong>Multi-market analysis</strong><span>Explore modelled outcomes and probabilities</span></div>
      <div><strong>Performance transparency</strong><span>Review settled forecasts against actual results</span></div>
    </section>
    <section className="section" id="markets">
      <div className="eyebrow">THE KFI TOOLKIT</div><h2>One platform. Multiple perspectives.</h2>
      <p className="sectionLead">Move from fixture discovery to match-level analysis and historical model evaluation. Market availability depends on underlying data and model readiness.</p>
      <div className="marketGrid">{markets.map(m => <article className="market" key={m.name}><span>{m.tag}</span><h3>{m.name}</h3><p>{m.detail}</p></article>)}</div>
    </section>
    <section className="pricing">
      <div className="eyebrow">BUILT AROUND TRANSPARENCY</div><h2>Understand the numbers behind every forecast.</h2>
      <p className="sectionLead">KFI separates model probabilities, historical evaluation and data coverage. Forecasts are estimates, not certainties, and performance is reported only where settled results are available.</p>
      <div className="actions"><a className="primary" href="/performance">Explore model performance</a><a className="secondary" href="/coverage">View data coverage</a></div>
    </section>
    <footer>© {new Date().getFullYear()} Kyalo Football Intelligence · Statistical analysis, not guaranteed outcomes.</footer>
  </main>;
}
