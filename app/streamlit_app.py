from datetime import date, timedelta
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd
import streamlit as st
import plotly.express as px
from kfi.storage import load_fixtures, load_stats
from kfi.models import predict_match, probability_label
from kfi.ingest import sync_date, sync_team_history

st.set_page_config(page_title="Kyalo Football Intelligence", page_icon="⚽", layout="wide")
st.title("⚽ Kyalo Football Intelligence")
st.caption("Worldwide football data collection and probabilistic match analysis | MVP v0.1")

with st.sidebar:
    st.header("Data collection")
    day = st.date_input("Fixture date", value=date.today())
    timezone = st.text_input("Display timezone", "Africa/Nairobi")
    if st.button("Sync fixtures from API-Football", use_container_width=True):
        try:
            with st.spinner("Downloading fixtures..."):
                count = sync_date(day.isoformat(), timezone)
            st.success(f"Processed {count} fixtures.")
        except Exception as e: st.error(str(e))
    st.caption("Requires API_FOOTBALL_KEY in your .env file.")
    if st.button("Build recent team histories", use_container_width=True):
        try:
            df0 = load_fixtures()
            ids = pd.concat([df0.home_id, df0.away_id]).dropna().unique().tolist()
            with st.spinner("Collecting recent completed matches and available stats..."):
                nf, ns = sync_team_history(ids)
            st.success(f"Stored {nf} recent fixtures and {ns} team-stat rows.")
        except Exception as e: st.error(str(e))

fixtures = load_fixtures()
if fixtures.empty:
    st.info("No fixtures stored yet. Add your API key, then use 'Sync fixtures from API-Football'.")
    st.markdown("**MVP workflow:** sync fixtures → build recent team histories → select a match → review probabilities.")
    st.stop()

fixtures["date"] = pd.to_datetime(fixtures.date, errors="coerce", utc=True)
selected_day = pd.Timestamp(day).tz_localize("UTC")
today = fixtures[fixtures.date.dt.date == day]
if today.empty:
    today = fixtures[fixtures.date.dt.date >= day].sort_values("date").head(200)
if today.empty:
    st.warning("No stored fixtures for this date or later. Sync another date.")
    st.stop()

c1,c2,c3 = st.columns(3)
c1.metric("Stored fixtures", f"{len(fixtures):,}")
c2.metric("Competitions", f"{fixtures.league.nunique():,}")
c3.metric("Teams", f"{pd.concat([fixtures.home_team,fixtures.away_team]).nunique():,}")

league_options = ["All competitions"] + sorted(today.league.dropna().unique().tolist())
league = st.selectbox("Competition", league_options)
view = today if league == "All competitions" else today[today.league == league]
view = view.sort_values("date")
labels = {int(r.fixture_id): f"{r.home_team} vs {r.away_team} — {r.league}" for r in view.itertuples()}
if not labels:
    st.warning("No fixtures match this filter."); st.stop()
fixture_id = st.selectbox("Select match", list(labels), format_func=lambda x: labels[x])
row = view[view.fixture_id.astype(int) == int(fixture_id)].iloc[0].to_dict()
history = fixtures[(fixtures.status == "FT") & (fixtures.fixture_id.astype(str) != str(fixture_id))].copy()
stat_history = load_stats()

try:
    pred = predict_match(row, history, stat_history)
except Exception as e:
    st.error(f"Could not generate prediction: {e}"); st.stop()

st.subheader(f"{row['home_team']} vs {row['away_team']}")
st.caption(f"{row['league']} · {row.get('country','')} · {row.date}")
a,b,c = st.columns(3)
a.metric("Home win", f"{pred['home_win']:.1%}")
b.metric("Draw", f"{pred['draw']:.1%}")
c.metric("Away win", f"{pred['away_win']:.1%}")

left,right = st.columns(2)
with left:
    st.markdown("#### Goals and BTTS")
    market = pd.DataFrame({"Market":["Over 1.5 goals","Over 2.5 goals","Over 3.5 goals","Under 2.5 goals","Under 3.5 goals","BTTS – Yes","BTTS – No"],"Probability":[pred['over_1_5'],pred['over_2_5'],pred['over_3_5'],pred['under_2_5'],pred['under_3_5'],pred['btts_yes'],pred['btts_no']]})
    st.dataframe(market.style.format({"Probability":"{:.1%}"}), hide_index=True, use_container_width=True)
with right:
    st.markdown("#### Double chance")
    dc = pd.DataFrame({"Market":["Home or Draw (1X)","Away or Draw (X2)","Home or Away (12)"],"Probability":[pred['home_or_draw'],pred['way_or_draw'],pred['home_or_away']]})
    st.dataframe(dc.style.format({"Probability":"{:.1%}"}), hide_index=True, use_container_width=True)
    st.markdown("#### Correct score candidates")
    st.write(pred["top_scores"])

st.markdown("#### Corners and cards")
cc1,cc2,cc3 = st.columns(3)
cc1.metric("Expected corners", "Not enough data" if pred.get("expected_corners") is None else pred["nexpected_corners"])
cc2.metric("Expected yellow cards", "Not enough data" if pred.get("expected_yellow_cards") is None else pred["expected_yellow_cards"])
cc3.metric("Expected red cards", "Not enough data" if pred.get("expected_red_cards") is None else pred["expected_red_cards"])

st.markdown("#### Model inputs and limitations")
st.write(f"Estimated goals: **{pred['home_xg_model']} – {pred['away_xg_model']}**")
st.warning("These are model probabilities, not guarantees or betting instructions. The current MVP uses a baseline Poisson model with shrinkage. It does not yet incorporate lineups, injuries, bookmaker prices, league-specific calibration or out-of-sample validation. Corners/cards are withheld until enough historical statistics are available.")

st.download_button("Download prediction as CSV", pd.DataFrame([pred]).to_csv(index=False), file_name=f"kfi_prediction_{fixture_id}.csv", mime="text/csv")
