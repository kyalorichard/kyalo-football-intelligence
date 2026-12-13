from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from kfi.ingest import sync_date, sync_team_history
from kfi.models import predict_match, walk_forward_backtest
from kfi.storage import load_fixtures, load_stats

st.set_page_config(
    page_title="Kyalo Football Intelligence",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
:root { --kfi-bg:#0b1220; --kfi-panel:#121d30; --kfi-line:#26364d; --kfi-accent:#43c6ac; }
.block-container {padding-top:1.45rem; padding-bottom:3rem; max-width:1500px;}
[data-testid="stSidebar"] {background:linear-gradient(180deg,#101a2b 0%,#0b1220 100%);}
.kfi-eyebrow {color:#43c6ac; font-size:.72rem; font-weight:700; letter-spacing:.16em; text-transform:uppercase;}
.kfi-subtitle {color:#9aabc1; font-size:.92rem; margin-top:-.45rem;}
.kfi-card {background:linear-gradient(145deg,#15243a,#101a2b); border:1px solid #293a52; border-radius:14px; padding:16px 18px; min-height:104px;}
.kfi-label {color:#9aabc1; font-size:.75rem; text-transform:uppercase; letter-spacing:.08em;}
.kfi-value {color:#f4f7fb; font-size:1.65rem; font-weight:700; margin-top:7px;}
.kfi-note {color:#91a3ba; font-size:.75rem; margin-top:3px;}
div[data-testid="stMetric"] {background:#121d30; border:1px solid #26364d; padding:14px 16px; border-radius:12px;}
div[data-testid="stMetricLabel"] {color:#9aabc1;}
h1,h2,h3 {letter-spacing:-.025em;}
</style>
""", unsafe_allow_html=True)


def metric_card(label: str, value: str, note: str = ""):
    st.markdown(
        f'<div class="kfi-card"><div class="kfi-label">{label}</div>'
        f'<div class="kfi-value">{value}</div><div class="kfi-note">{note}</div></div>',
        unsafe_allow_html=True,
    )


def safe_num(series):
    return pd.to_numeric(series, errors="coerce")


@st.cache_data(ttl=90, show_spinner=False)
def get_data():
    return load_fixtures(), load_stats()


fixtures, stat_history = get_data()
if not fixtures.empty:
    fixtures["date"] = pd.to_datetime(fixtures["date"], errors="coerce", utc=True)
    for col in ["fixture_id", "league_id", "home_id", "away_id", "home_goals", "away_goals"]:
        if col in fixtures:
            fixtures[col] = safe_num(fixtures[col])

with st.sidebar:
    st.markdown('<div class="kfi-eyebrow">KYALO SPORTS INTELLIGENCE</div>', unsafe_allow_html=True)
    st.title("⚽ KFI")
    st.caption("Football analytics platform")
    page = st.radio(
        "WORKSPACE",
        ["Prediction centre", "Executive overview", "Match intelligence", "Scientific laboratory", "Model validation", "Data quality"],
        label_visibility="visible",
    )
    st.divider()
    st.subheader("Data operations")
    sync_day = st.date_input("Fixture date", value=date.today())
    timezone = st.text_input("Timezone", "Africa/Nairobi")
    if st.button("↻  Synchronise fixtures", use_container_width=True):
        try:
            with st.spinner("Connecting to API-Football…"):
                count = sync_date(sync_day.isoformat(), timezone)
            get_data.clear()
            st.success(f"{count} fixtures retrieved.")
            st.rerun()
        except Exception as exc:
            st.error(str(exc))
    if st.button("Build team histories", use_container_width=True):
        try:
            current, _ = get_data()
            if current.empty:
                st.warning("Synchronise fixtures first.")
            else:
                ids = pd.concat([current["home_id"], current["away_id"]]).dropna().astype(int).unique().tolist()
                with st.spinner("Collecting recent completed matches and available statistics…"):
                    n_fix, n_stats = sync_team_history(ids, max_teams=8, max_stat_fixtures=15)
                get_data.clear()
                st.success(f"{n_fix} historical fixtures; {n_stats} team-stat rows.")
                st.caption("Quota protection: this refresh is limited to 8 team-history requests and up to 15 fixture-statistics requests. It is a sample refresh, not a complete global historical archive.")
                st.rerun()
        except Exception as exc:
            st.error(str(exc))
    st.divider()
    st.caption("DATA STATUS")
    st.write(f"Fixtures stored: **{len(fixtures):,}**")
    st.write(f"Statistics rows: **{len(stat_history):,}**")
    st.caption("KFI · Research build 0.2")


st.markdown('<div class="kfi-eyebrow">GLOBAL FOOTBALL INTELLIGENCE</div>', unsafe_allow_html=True)
st.title("Kyalo Football Intelligence")
st.markdown('<div class="kfi-subtitle">Scientific match analysis · Probabilistic forecasting · Model transparency</div>', unsafe_allow_html=True)
st.write("")

if fixtures.empty:
    st.info("The analytical workspace is ready. Connect your API-Football key in Streamlit Secrets, then synchronise a fixture date from the sidebar.")
    st.code('API_FOOTBALL_KEY = "your-private-api-key"', language="toml")
    st.markdown("### Platform modules")
    cols = st.columns(4)
    for col, title, detail in zip(cols, ["Match intelligence", "Statistical modelling", "Model validation", "Data quality"], ["Team form and match probabilities", "Goals, corners and cards distributions", "Walk-forward evaluation and calibration", "Coverage, missingness and freshness"]):
        with col:
            metric_card(title, "READY", detail)
    st.stop()

completed = fixtures[
    fixtures["status"].astype(str).str.upper().isin(["FT", "AET", "PEN"])
    & fixtures["home_goals"].notna()
    & fixtures["away_goals"].notna()
].copy()
upcoming = fixtures[fixtures["status"].astype(str).str.upper().isin(["NS", "TBD", "PST"])].copy()
countries = fixtures["country"].dropna().nunique() if "country" in fixtures else 0
leagues = fixtures["league"].dropna().nunique() if "league" in fixtures else 0


if page == "Prediction centre":
    st.subheader("Match prediction centre")
    st.write("Choose a date, competition and fixture to view estimated probabilities. No statistical expertise is required.")
    prediction_date = st.date_input("1. Match date", value=date.today(), key="prediction_date")
    day_matches = fixtures[fixtures["date"].dt.date == prediction_date].copy()
    if day_matches.empty:
        st.info("No matches are stored for this date. Retrieve fixtures below.")
        chosen_sync_day = st.date_input("Date to retrieve", value=prediction_date, key="prediction_sync_date")
        if st.button("Load fixtures for this date", type="primary"):
            try:
                with st.spinner("Retrieving fixtures…"):
                    retrieved = sync_date(chosen_sync_day.isoformat(), "Africa/Nairobi")
                get_data.clear()
                if retrieved:
                    st.success(f"Retrieved {retrieved} fixtures. Refreshing…")
                    st.rerun()
                else:
                    st.warning("No fixtures were returned for that date. Try another date.")
            except Exception as exc:
                st.error(f"Fixture retrieval failed: {exc}")
    else:
        competition_names = ["All competitions"] + sorted(day_matches["league"].dropna().unique().tolist())
        competition = st.selectbox("2. Competition", competition_names, key="prediction_competition")
        if competition != "All competitions":
            day_matches = day_matches[day_matches["league"] == competition]
        fixture_options = {int(row.fixture_id): f"{row.home_team} vs {row.away_team} · {row.league}" for row in day_matches.itertuples()}
        selected_fixture_id = st.selectbox("3. Select match", list(fixture_options), format_func=lambda value: fixture_options[value], key="prediction_fixture")
        selected_match = day_matches[day_matches["fixture_id"] == selected_fixture_id].iloc[0].to_dict()
        prior_matches = completed[(completed["league_id"] == selected_match.get("league_id")) & (completed["date"] < selected_match["date"]) & (completed["fixture_id"] != selected_fixture_id)].copy()
        if not stat_history.empty and "fixture_id" in stat_history.columns:
            prediction_stats = stat_history.merge(fixtures[["fixture_id", "date", "league_id"]].drop_duplicates("fixture_id"), on="fixture_id", how="left")
            prediction_stats = prediction_stats[(prediction_stats["date"] < selected_match["date"]) & (prediction_stats["league_id"] == selected_match.get("league_id"))].drop(columns=["date", "league_id"], errors="ignore")
        else:
            prediction_stats = stat_history
        try:
            forecast = predict_match(selected_match, prior_matches, prediction_stats)
        except Exception as exc:
            st.error(f"This match could not be modelled: {exc}")
            st.stop()
        st.markdown(f"### {selected_match['home_team']} vs {selected_match['away_team']}")
        st.caption(f"{selected_match.get('league', 'Competition')} · {selected_match.get('country', '')} · {selected_match['date']}")
        if len(prior_matches) < 30:
            st.warning(f"Limited historical sample: {len(prior_matches)} earlier matches from this competition. Treat estimates as exploratory.")
        elif len(prior_matches) < 100:
            st.info(f"Moderate historical sample: {len(prior_matches)} earlier competition matches. Forecasts are not calibrated.")
        else:
            st.success(f"{len(prior_matches)} earlier competition matches are available. This does not guarantee predictive accuracy.")
        st.markdown("#### Match result probabilities")
        p1, pdraw, p2 = st.columns(3)
        p1.metric("Home win", f"{forecast['home_win']:.1%}")
        pdraw.metric("Draw", f"{forecast['draw']:.1%}")
        p2.metric("Away win", f"{forecast['away_win']:.1%}")
        left, right = st.columns(2)
        with left:
            st.markdown("#### Goals markets")
            goals_table = pd.DataFrame({"Market": ["Over 1.5 goals", "Over 2.5 goals", "Over 3.5 goals", "Under 2.5 goals", "Both teams to score — Yes", "Both teams to score — No"], "Estimated probability": [forecast["over_1_5"], forecast["over_2_5"], forecast["over_3_5"], forecast["under_2_5"], forecast["btts_yes"], forecast["btts_no"]]})
            st.dataframe(goals_table.style.format({"Estimated probability": "{:.1%}"}), hide_index=True, use_container_width=True)
        with right:
            st.markdown("#### Double chance")
            dc_table = pd.DataFrame({"Market": ["Home or draw (1X)", "Away or draw (X2)", "Either team wins (12)"], "Estimated probability": [forecast["home_or_draw"], forecast["away_or_draw"], forecast["home_or_away"]]})
            st.dataframe(dc_table.style.format({"Estimated probability": "{:.1%}"}), hide_index=True, use_container_width=True)
        st.markdown("#### Expected goals and likely scorelines")
        x1, x2 = st.columns(2)
        x1.metric("Home expected goals", f"{forecast['home_xg_model']:.2f}")
        x2.metric("Away expected goals", f"{forecast['away_xg_model']:.2f}")
        st.write(f"**Most likely scorelines:** {forecast['top_scores']}")
        st.markdown("#### Additional markets")
        c1, c2, c3 = st.columns(3)
        c1.metric("Expected total corners", "Not enough data" if forecast["expected_corners"] is None else f"{forecast['expected_corners']:.1f}")
        c2.metric("Expected yellow cards", "Not enough data" if forecast["expected_yellow_cards"] is None else f"{forecast['expected_yellow_cards']:.1f}")
        c3.metric("Expected red cards", "Not enough data" if forecast["expected_red_cards"] is None else f"{forecast['expected_red_cards']:.2f}")
        st.download_button("Download this match prediction", pd.DataFrame([forecast]).drop(columns=["score_matrix"], errors="ignore").to_csv(index=False), file_name=f"kfi_prediction_{selected_fixture_id}.csv", mime="text/csv", use_container_width=True)
        with st.expander("How should I interpret these predictions?"):
            st.write("Each percentage is an estimated probability based on earlier matches in the same competition. A 60% estimate is not a guarantee; it represents the model probability under its assumptions.")
            st.write("The current goal model is a research baseline and is not yet calibrated against a sufficiently large independent test set. Corners and cards appear only when enough historical statistics are available. Missing provider data is not treated as zero.")
            st.write("The highest probability is not a guaranteed selection or proof of bookmaker value. Value assessment requires current odds and a validated probability model.")

elif page == "Executive overview":
    st.subheader("Global match pulse")
    k1,k2,k3,k4 = st.columns(4)
    with k1: metric_card("Fixtures indexed", f"{len(fixtures):,}", "All competitions in local store")
    with k2: metric_card("Completed matches", f"{len(completed):,}", "Available for historical analysis")
    with k3: metric_card("Competitions", f"{leagues:,}", f"{countries:,} countries represented")
    with k4: metric_card("Upcoming fixtures", f"{len(upcoming):,}", "In currently synchronised dataset")

    st.markdown("### Competition landscape")
    if not fixtures.empty and "league" in fixtures:
        comp = fixtures.groupby(["league","country"], dropna=False).size().reset_index(name="fixtures").sort_values("fixtures", ascending=False).head(15)
        fig = px.bar(comp, x="fixtures", y="league", color="country", orientation="h", title="Competitions represented in the data store")
        fig.update_layout(template="plotly_dark", height=440, margin=dict(l=10,r=10,t=55,b=10), legend_title="Country")
        st.plotly_chart(fig, use_container_width=True)
    left,right = st.columns(2)
    with left:
        st.markdown("### Recent completed matches")
        recent = completed.sort_values("date", ascending=False).head(12)
        if recent.empty:
            st.caption("No completed matches have been collected yet.")
        else:
            display = recent[["date","league","home_team","home_goals","away_goals","away_team"]].copy()
            display["date"] = display["date"].dt.strftime("%d %b %Y")
            st.dataframe(display, hide_index=True, use_container_width=True)
    with right:
        st.markdown("### Upcoming fixtures")
        next_matches = upcoming.sort_values("date").head(12)
        if next_matches.empty:
            st.caption("No upcoming fixtures in the current local store.")
        else:
            display = next_matches[["date","league","home_team","away_team"]].copy()
            display["date"] = display["date"].dt.strftime("%d %b %H:%M UTC")
            st.dataframe(display, hide_index=True, use_container_width=True)
    st.caption("Coverage is determined by the competitions and dates actually ingested. This page does not imply complete worldwide coverage.")

elif page == "Match intelligence":
    st.subheader("Match intelligence centre")
    available = fixtures.sort_values("date")
    date_values = sorted(available["date"].dropna().dt.date.unique().tolist())
    chosen_date = st.date_input("Match date", value=date_values[-1] if date_values else date.today())
    day_df = available[available["date"].dt.date == chosen_date]
    if day_df.empty:
        st.warning("No fixtures are stored for this date. Use Synchronise fixtures in the sidebar.")
        st.stop()
    comps = ["All competitions"] + sorted(day_df["league"].dropna().unique().tolist())
    comp_choice = st.selectbox("Competition", comps)
    if comp_choice != "All competitions":
        day_df = day_df[day_df["league"] == comp_choice]
    options = {int(r.fixture_id): f"{r.home_team} vs {r.away_team} · {r.league}" for r in day_df.itertuples()}
    chosen_id = st.selectbox("Select fixture", list(options), format_func=lambda x: options[x])
    match = day_df[day_df["fixture_id"] == chosen_id].iloc[0].to_dict()
    # Strict pre-match information set: same competition and only matches completed before kickoff.
    hist = completed[
        (completed["league_id"] == match.get("league_id"))
        & (completed["date"] < match["date"])
        & (completed["fixture_id"] != chosen_id)
    ].copy()
    if len(hist) < 10:
        st.warning(f"Limited competition-specific history ({len(hist)} completed matches). Treat the forecast as exploratory.")
    # Join statistic rows to fixture metadata and enforce the same pre-kickoff,
    # same-competition information set used by the goal model.
    if not stat_history.empty and "fixture_id" in stat_history.columns:
        stat_context = stat_history.merge(
            fixtures[["fixture_id", "date", "league_id"]].drop_duplicates("fixture_id"),
            on="fixture_id", how="left"
        )
        stat_context = stat_context[
            (stat_context["date"] < match["date"])
            & (stat_context["league_id"] == match.get("league_id"))
        ].drop(columns=["date", "league_id"], errors="ignore")
    else:
        stat_context = stat_history
    try:
        pred = predict_match(match, hist, stat_context)
    except Exception as exc:
        st.error(f"Could not estimate this fixture: {exc}")
        st.stop()
    st.markdown(f"## {match['home_team']}  **vs**  {match['away_team']}")
    st.caption(f"{match.get('league','')} · {match.get('country','')} · {match['date']}")
    a,b,c = st.columns(3)
    a.metric("Home win", f"{pred['home_win']:.1%}")
    b.metric("Draw", f"{pred['draw']:.1%}")
    c.metric("Away win", f"{pred['away_win']:.1%}")
    st.markdown("### Outcome probability profile")
    outcome = pd.DataFrame({"Outcome":["Home win","Draw","Away win"],"Probability":[pred["home_win"],pred["draw"],pred["away_win"]]})
    fig = px.bar(outcome,x="Outcome",y="Probability",text=outcome["Probability"].map(lambda x:f"{x:.1%}"), range_y=[0,1])
    fig.update_traces(textposition="outside")
    fig.update_layout(template="plotly_dark",height=300,showlegend=False,margin=dict(l=10,r=10,t=15,b=10),yaxis_tickformat=".0%")
    st.plotly_chart(fig,use_container_width=True)
    l,r = st.columns(2)
    with l:
        st.markdown("### Goals and BTTS")
        goals = pd.DataFrame({"Market":["Over 1.5","Over 2.5","Over 3.5","Under 2.5","Under 3.5","BTTS Yes","BTTS No"],"Probability":[pred["over_1_5"],pred["over_2_5"],pred["over_3_5"],pred["under_2_5"],pred["under_3_5"],pred["btts_yes"],pred["btts_no"]]})
        st.dataframe(goals.style.format({"Probability":"{:.1%}"}),hide_index=True,use_container_width=True)
        st.metric("Model expected goals",f"{pred['home_xg_model']:.2f} – {pred['away_xg_model']:.2f}")
    with r:
        st.markdown("### Double chance")
        dc = pd.DataFrame({"Market":["1X · Home or draw","X2 · Away or draw","12 · Either team wins"],"Probability":[pred["home_or_draw"],pred["away_or_draw"],pred["home_or_away"]]})
        st.dataframe(dc.style.format({"Probability":"{:.1%}"}),hide_index=True,use_container_width=True)
        st.markdown("### Most likely scorelines")
        st.write(pred["top_scores"])
    st.markdown("### Corners and cards")
    x,y,z = st.columns(3)
    x.metric("Expected total corners", "Insufficient data" if pred["expected_corners"] is None else f"{pred['expected_corners']:.2f}")
    y.metric("Expected yellow cards", "Insufficient data" if pred["expected_yellow_cards"] is None else f"{pred['expected_yellow_cards']:.2f}")
    z.metric("Expected red cards", "Insufficient data" if pred["expected_red_cards"] is None else f"{pred['expected_red_cards']:.2f}")
    if pred["expected_corners"] is not None:
        st.caption(f"Corner count model: {pred['corners_model_family']}; Over 8.5: {pred['corners_over_8_5']:.1%} · Over 9.5: {pred['corners_over_9_5']:.1%} · Over 10.5: {pred['corners_over_10_5']:.1%}")
    if pred["expected_yellow_cards"] is not None:
        st.caption(f"Yellow-card count model: {pred['cards_model_family']}; Over 2.5: {pred['yellow_over_2_5']:.1%} · Over 3.5: {pred['yellow_over_3_5']:.1%} · Over 4.5: {pred['yellow_over_4_5']:.1%}")
    st.markdown("### Scoreline probability matrix")
    score_fig = px.imshow(
        np.asarray(pred["score_matrix"]),
        x=list(range(12)), y=list(range(12)),
        labels={"x":"Away goals","y":"Home goals","color":"Probability"},
        text_auto=".1%", aspect="auto", color_continuous_scale="Tealgrn"
    )
    score_fig.update_layout(template="plotly_dark", height=430, margin=dict(l=10,r=10,t=20,b=10))
    st.plotly_chart(score_fig, use_container_width=True)
    st.info(f"Model specification: {pred['model_status']}. Training sample: {pred['history_n']} prior same-competition matches. This is an uncalibrated research baseline, not a certainty.")
    st.download_button("Download match analysis (CSV)",pd.DataFrame([pred]).to_csv(index=False),file_name=f"kfi_match_{chosen_id}.csv",mime="text/csv")

elif page == "Scientific laboratory":
    st.subheader("Scientific analysis laboratory")
    if completed.empty:
        st.info("Collect completed matches to unlock the statistical laboratory.")
        st.stop()
    comp_list = ["All competitions"] + sorted(completed["league"].dropna().unique().tolist())
    selected_comp = st.selectbox("Analytical population",comp_list)
    sample = completed if selected_comp == "All competitions" else completed[completed["league"] == selected_comp]
    sample = sample.copy()
    sample["total_goals"] = sample["home_goals"] + sample["away_goals"]
    sample["goal_difference"] = sample["home_goals"] - sample["away_goals"]
    n = len(sample)
    c1,c2,c3,c4 = st.columns(4)
    c1.metric("Matches",f"{n:,}")
    c2.metric("Mean total goals",f"{sample.total_goals.mean():.2f}")
    c3.metric("Home win rate",f"{(sample.home_goals>sample.away_goals).mean():.1%}")
    c4.metric("BTTS rate",f"{((sample.home_goals>0)&(sample.away_goals>0)).mean():.1%}")
    l,r = st.columns(2)
    with l:
        fig = px.histogram(sample,x="total_goals",nbins=10,title="Empirical total-goals distribution")
        fig.update_layout(template="plotly_dark",height=360)
        st.plotly_chart(fig,use_container_width=True)
    with r:
        result_counts = pd.Series(np.select([sample.home_goals>sample.away_goals,sample.home_goals==sample.away_goals],[ "Home win","Draw"],default="Away win")).value_counts().rename_axis("Outcome").reset_index(name="Matches")
        fig = px.pie(result_counts,names="Outcome",values="Matches",hole=.55,title="Observed match outcomes")
        fig.update_layout(template="plotly_dark",height=360)
        st.plotly_chart(fig,use_container_width=True)
    st.markdown("### Descriptive statistics")
    st.dataframe(sample[["home_goals","away_goals","total_goals","goal_difference"]].describe().T,use_container_width=True)
    st.markdown("### Data-driven interpretation")
    st.write(f"The selected population contains {n:,} completed matches. Mean goals are {sample.total_goals.mean():.2f}; the empirical home-win proportion is {(sample.home_goals>sample.away_goals).mean():.1%}. These are descriptive estimates and should not be interpreted as causal effects or future-match probabilities.")

elif page == "Model validation":
    st.subheader("Out-of-sample model validation")
    st.caption("Chronological walk-forward backtest. Each evaluated match is predicted only from earlier completed matches in the same competition.")
    max_test = st.slider("Maximum test matches",min_value=30,max_value=300, value=100,step=10)
    if st.button("Run walk-forward backtest",type="primary"):
        with st.spinner("Evaluating chronological forecasts…"):
            report, predictions = walk_forward_backtest(completed,max_test=max_test)
        if report.get("n_test",0) == 0:
            st.warning(report.get("message","Insufficient history for validation."))
        else:
            st.session_state["kfi_backtest_report"] = report
            st.session_state["kfi_backtest_predictions"] = predictions
    report = st.session_state.get("kfi_backtest_report")
    predictions = st.session_state.get("kfi_backtest_predictions")
    if report:
        a,b,c,d = st.columns(4)
        a.metric("Test matches",f"{report['n_test']:,}")
        b.metric("Multiclass Brier",f"{report['brier']:.4f}")
        c.metric("Log loss",f"{report['log_loss']:.4f}")
        d.metric("Accuracy",f"{report['accuracy']:.1%}")
        st.caption("Lower Brier and log loss are better; accuracy alone does not assess probability calibration.")
        st.dataframe(pd.DataFrame([report]),use_container_width=True)
        if predictions is not None and not predictions.empty:
            st.markdown("### Forecast audit trail")
            st.dataframe(predictions,use_container_width=True,hide_index=True)
            st.download_button("Download backtest results",predictions.to_csv(index=False),file_name="kfi_walk_forward_backtest.csv",mime="text/csv")
    else:
        st.info("Run the backtest to calculate metrics. A meaningful evaluation requires sufficient chronological match history.")

elif page == "Data quality":
    st.subheader("Data quality and coverage centre")
    total = len(fixtures)
    missing_score = int(fixtures[["home_goals","away_goals"]].isna().any(axis=1).sum())
    duplicate_ids = int(fixtures["fixture_id"].duplicated().sum())
    missing_dates = int(fixtures["date"].isna().sum())
    q1,q2,q3,q4 = st.columns(4)
    q1.metric("Fixture records",f"{total:,}")
    q2.metric("Missing score fields",f"{missing_score:,}")
    q3.metric("Duplicate fixture IDs",f"{duplicate_ids:,}")
    q4.metric("Missing dates",f"{missing_dates:,}")
    st.markdown("### Field completeness")
    completeness = fixtures.notna().mean().mul(100).sort_values().reset_index()
    completeness.columns=["Field","Completeness (%)"]
    fig=px.bar(completeness,x="Completeness (%)",y="Field",orientation="h",range_x=[0,100])
    fig.update_layout(template="plotly_dark",height=420,margin=dict(l=10,r=10,t=15,b=10))
    st.plotly_chart(fig,use_container_width=True)
    st.markdown("### Competition coverage in stored data")
    coverage=fixtures.groupby(["country","league"],dropna=False).agg(fixtures=("fixture_id","count"),first_seen=("date","min"),last_seen=("date","max")).reset_index().sort_values("fixtures",ascending=False)
    st.dataframe(coverage,use_container_width=True,hide_index=True)
    st.caption("This is local-store coverage, not the provider's full catalogue. API-Football exposes competition-level coverage flags; ingestion should consult those flags before scheduling statistics, lineups, odds or injury requests.")

