type Prediction = {
  prediction_id?: string; fixture_id?: string | number; home_team?: string; away_team?: string;
  competition?: string; fixture_date?: string; prediction_1x2?: string; generated_at_utc?: string;
  p_home?: number; p_draw?: number; p_away?: number; p_over_2_5?: number; p_btts_yes?: number;
};

async function getPredictions(): Promise<Prediction[]> {
  const base=process.env.NEXT_PUBLIC_KFI_API_URL;
  if(!base) return [];
  try {
    const response=await fetch(`${base.replace(/\/$/,"")}/v1/predictions?limit=30`,{next:{revalidate:60}});
    if(!response.ok) return [];
    const data=await response.json();
    return Array.isArray(data.items)?data.items:[];
  } catch { return []; }
}

export default async function PredictionsPage() {
  const items=await getPredictions();
  return <main className="section pageSection">
    <a className="brand" href="/">KFI<span>●</span></a>
    <div className="eyebrow">MATCH INTELLIGENCE</div><h2>Latest predictions</h2>
    <p className="sectionLead">Public match summaries from the KFI prediction ledger. Premium model details require an active subscription.</p>
    {items.length===0?<div className="empty"><h3>Prediction feed is being connected</h3><p>The commercial API is not yet configured or no predictions have been published. The internal Streamlit dashboard remains available separately.</p></div>:
      <div className="predictionList">{items.map((p,i)=><article className="prediction" key={p.prediction_id??i}>
        <div><small>{p.competition??"Football"} · {p.fixture_date??"Fixture date pending"}</small><h3>{p.home_team??"Home"} <span>vs</span> {p.away_team??"Away"}</h3></div>
        <div className="predictionPick"><small>1X2 outlook</small><strong>{p.prediction_1x2??"Analysis pending"}</strong></div>
      </article>)}</div>}
    <p className="fine">Predictions are statistical estimates, not guarantees. Always assess risk responsibly.</p>
  </main>;
}
