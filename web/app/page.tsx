const markets = ["1X2", "Over / Under", "Both Teams to Score", "Double Chance", "Correct Score", "Corners & Cards"];

export default function HomePage() {
  return (
    <main>
      <nav className="nav">
        <a className="brand" href="/">KFI<span>●</span></a>
        <div className="navLinks"><a href="/fixtures">Fixtures</a><a href="/coverage">Coverage</a><a href="/predictions">Predictions</a><a href="/performance">Performance</a><a href="#markets">Markets</a><a href="#pricing">Pricing</a></div>
        <div className="navActions"><a className="login" href="/login">Sign in</a><a className="login" href="/dashboard">Dashboard</a></div>
      </nav>
      <section className="hero">
        <div className="eyebrow">GLOBAL FOOTBALL INTELLIGENCE</div>
        <h1>Understand the game.<br/><em>Predict with intelligence.</em></h1>
        <p>Football predictions backed by statistical modelling, match data and transparent performance tracking.</p>
        <div className="actions"><a className="primary" href="/fixtures">Explore fixtures</a><a className="secondary" href="/predictions">View predictions</a><a className="secondary" href="/performance">Model performance</a></div>
        <div className="heroNote">No guaranteed outcomes. Independent analysis. Verified historical records.</div>
      </section>
      <section className="metrics" id="intelligence">
        <div><strong>Global</strong><span>Football coverage</span></div><div><strong>Multi-market</strong><span>Prediction intelligence</span></div><div><strong>Verified</strong><span>Historical tracking</span></div>
      </section>
      <section className="section" id="markets">
        <div className="eyebrow">MATCH INTELLIGENCE</div><h2>More than a match tip.</h2>
        <p className="sectionLead">Explore probability-led analysis across the markets that matter.</p>
        <div className="marketGrid">{markets.map(m => <article className="market" key={m}><span>↗</span><h3>{m}</h3><p>Model probabilities, match context and performance history.</p></article>)}</div>
      </section>
      <section className="pricing" id="pricing"><div className="eyebrow">MEMBERSHIP</div><h2>Choose your level of insight.</h2><div className="plans">
        {[["Starter","$3"],["Professional","$7"],["VIP","$15"]].map(([name,price]) => <article className="plan" key={name}><h3>{name}</h3><strong>{price}<small>/ month</small></strong><p>Predictions, statistics and match intelligence for your workflow.</p><a href="/signup">Get started</a></article>)}
      </div><p className="fine">Prices are indicative launch pricing and may vary by market, currency and applicable taxes.</p></section>
      <footer>© {new Date().getFullYear()} Kyalo Football Intelligence · Data-led analysis, not guaranteed outcomes.</footer>
    </main>
  );
}
