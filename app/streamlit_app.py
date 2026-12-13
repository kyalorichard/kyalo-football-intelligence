from datetime import date
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import pandas as pd
import streamlit as st
from kfi.ingest import sync_date, sync_team_history
from kfi.models import predict_match
from kfi.storage import load_fixtures, load_stats

st.set_page_config(page_title="Kyalo Football Intelligence", page_icon="⚽", layout="wide")
st.title("⚽ Kyalo Football Intelligence")
st.caption("Worldwide football data collection and probabilistic match analysis · MVP v0.1")

with st.sidebar:
    st.header("Data collection")
    match_date = st.date_input("Fixture date", value=date.today())
    timezone = st.text_input("Display timezone", "Africa/Nairobi")
    if st.button("Sync fixtures from API-Football", use_container_width=True):
        try:
            with st.spinner("Retrieving fixtures..."):
                count = sync_date(match_date.isoformat(), timezone)
            st.success(f"Retrieved {count} fixtures.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
    if st.button("Build recent team histories", use_container_width=True):
        try:
            current = load_fixtures()
            team_ids = pd.concat([current["home_id"], current["away_id"]]).dropna().unique().tolist()
            with st.spinner("Retrieving recent completed matches and available statistics..."):
                fixture_count, stat_count = sync_team_history(team_ids)
            st.success(f"Stored {fixture_count} historical fixtures and {stat_count} team-stat rows.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))

fixtures = load_fixtures()
if fixtures.empty:
    st.info("No fixtures have been stored. Configure API_FOOTBALL_KEY in Streamlit Secrets, then sync a fixture date.")
    st.markdown("**Workflow:** sync fixtures → build recent team histories → select a match → inspect model probabilities.")
    st.stop()

fixtures["date"] = pd.to_datetime(fixtures["date"], errors="coerce", utc=True)
day_matches = fixtures[fixtures["date"].dt.date == match_date]
if day_matches.empty:
    day_matches = fixtures[fixtures["date"].dt.date >= match_date].sort_values("date").head(200)
if day_matches.empty:
    st.warning("No fixtures found for this date or later. Sync another date.")
    st.stop()

m1, m2, m3 = st.columns(3)
m1.metric("Stored fixtures", f"{len(fixtures):,}")
m2.metric("Competitions", f"{fixtures['league'].nunique():,}")
m3.metric("Teams", f"{pd.concat([fixtures['home_team'], fixtures['away_team']]).nunique():,}")

competitions = ["All competitions"] + sorted(day_matches["league"].dropna().unique().tolist())
competition = st.selectbox("Competition", competitions)
view = day_matches if competition == "All competitions" else day_matches[day_matches["league"] == competition]
view = view.sort_values("date")
labels = {
    int(row.fixture_id): f"{row.home_team} vs {row.away_team} — {row.league}"
    for row in view.itertuples()
}
if not labels:
    st.warning("No fixtures match this competition filter.")
    st.stop()

fixture_id = st.selectbox("Select match", list(labels), format_func=lambda value: labels[value])
selected = view[view["fixture_id"].astype(int) == int(fixture_id)].iloc[0].to_dict()
history = fixtures[(fixtures["status"] == "FT") & (fixtures["fixture_id"].astype(str) != str(fixture_id))].copy()
try:
    prediction = predict_match(selected, history, load_stats())
except Exception as exc:
    st.error(f"Prediction could not be generated: {exc}")
    st.stop()

st.subheader(f"{selected['home_team']} vs {selected['away_team']}")
st.caption(f"{selected['league']} · {selected.get('country') or 'Country unavailable'} · {selected['date']}")
p1, p2, p3 = st.columns(3)
p1.metric("Home win", f"{prediction['home_win']:.1%}")
p2.metric("Draw", f"{prediction['draw']:.1%}")
p3.metric("Away win", f"{prediction['away_win']:.1%}")

left, right = st.columns(2)
with left:
    st.markdown("#### Goals and both teams to score")
    goals_table = pd.DataFrame({
        "Market": ["Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "Under 2.5 goals", "Under 3.5 goals", "BTTS — Yes", "BTTS — No"],
        "Probability": [prediction["over_1_5"], prediction["over_2_5"], prediction["over_3_5"], prediction["under_2_5"], prediction["under_3_5"], prediction["btts_yes"], prediction["btts_no"]],
    })
    st.dataframe(goals_table.style.format({"Probability": "{:.1%}"}), hide_index=True, use_container_width=True)
with right:
    st.markdown("#### Double chance")
    dc_table = pd.DataFrame({
        "Market": ["Home or Draw (1X)", "Away or Draw (X2)", "Home or Away (12)"],
        "Probability": [prediction["home_or_draw"], prediction["away_or_draw"], prediction["home_or_away"]],
    })
    st.dataframe(dc_table.style.format({"Probability": "{:.1%}"}), hide_index=True, use_container_width=True)
    st.markdown("#### Most likely scorelines")
    st.write(prediction["top_scores"])

st.markdown("#### Corners and cards — historical averages")
c1, c2, c3 = st.columns(3)
c1.metric("Expected total corners", prediction.get("expected_corners") if prediction.get("expected_corners") is not None else "Insufficient data")
c2.metric("Expected yellow cards", prediction.get("expected_yellow_cards") if prediction.get("expected_yellow_cards") is not None else "Insufficient data")
c3.metric("Expected red cards", prediction.get("expected_red_cards") if prediction.get("expected_red_cards") is not None else "Insufficient data")

st.caption(f"Estimated goals: {prediction['home_xg_model']} – {prediction['away_xg_model']} · {prediction['model_status']}")
st.warning("Probabilities are model estimates, not guarantees. This MVP uses a baseline Poisson model and is not yet calibrated through rolling historical backtesting. Corners/cards probabilities are not yet implemented; historical averages are shown only when sufficient observations exist.")
st.download_button("Download prediction CSV", pd.DataFrame([prediction]).to_csv(index=False), file_name=f"kfi_prediction_{fixture_id}.csv", mime="text/csv")
