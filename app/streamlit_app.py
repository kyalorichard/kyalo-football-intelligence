from __future__ import annotations

from datetime import date, timedelta, datetime, timezone
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


def render_remote_logo(value, width: int = 64) -> bool:
    """Render only a usable remote image URL; ignore null or malformed provider values."""
    if not isinstance(value, str):
        return False
    url = value.strip()
    if not url.startswith(("https://", "http://")):
        return False
    try:
        st.image(url, width=width)
        return True
    except Exception:
        return False


def render_team_crest(team_name, logo_url=None, width: int = 64) -> bool:
    """Render provider crest, falling back to the exact-name logo registry."""
    valid = isinstance(logo_url, str) and logo_url.strip().startswith(("https://", "http://"))
    if not valid:
        logo_url = resolve_team_logo(team_name, team_logo_registry)
    return render_remote_logo(logo_url, width=width)

px.defaults.template = "plotly_white"
px.defaults.color_discrete_sequence = ["#0B3045", "#16803C", "#3478D1", "#72B8DC", "#657487"]

from kfi.ingest import sync_date, sync_fixture_catalog, sync_team_history
import kfi.ingest as ingest_module
from kfi.providers import configured_provider_names
import requests

def fetch_team_crest_registry(competition_seasons):
    """Optional crest lookup kept local to the app to avoid provider import coupling."""
    try:
        token = str(st.secrets.get("FOOTBALL_DATA_TOKEN", "")).strip()
    except Exception:
        token = ""
    if not token:
        return []
    results = {}
    session = requests.Session()
    session.headers.update({"X-Auth-Token": token})
    for code, season in sorted(set(competition_seasons)):
        try:
            response = session.get(
                f"https://api.football-data.org/v4/competitions/{code}/teams",
                params={"season": int(season)}, timeout=(5, 15)
            )
            response.raise_for_status()
            for team in response.json().get("teams", []):
                name, crest = team.get("name"), team.get("crest")
                if not name or not isinstance(crest, str) or not crest.startswith("https://"):
                    continue
                key = " ".join("".join(ch.lower() if ch.isalnum() else " " for ch in name).split())
                if key:
                    results[key] = {
                        "Normalized key": key, "Team": name, "Logo URL": crest,
                        "Providers": "football-data.org", "Logo records": 1
                    }
        except Exception:
            continue
    return list(results.values())
from kfi.models import (
    predict_match, walk_forward_backtest, walk_forward_model_comparison,
    reliability_table, calibrate_multiclass_holdout, prior_fixture_mask,
    calculate_elo_ratings, MODEL_VERSION, walk_forward_market_backtest
)
from kfi.competition import build_competition_table, build_team_match_history, team_form_summary
from kfi.team_identity import (apply_team_aliases, build_team_registry, find_name_collisions,
                               build_team_logo_registry, resolve_team_logo)
from kfi.team_performance import team_performance_table, team_venue_performance, compare_team_performance
from kfi.team_strength import build_team_strength_table
from kfi.storage import (load_fixtures, load_stats, save_performance_records, load_performance_records,
                         save_prediction_records, load_prediction_records, reconcile_prediction_records,
                         check_database_connection, get_last_database_error)

st.set_page_config(
    page_title="Kyalo Football Intelligence",
    page_icon="⚽",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@400;500;600;700;800&display=swap');
:root {
  --kfi-bg:#F7F9FB; --kfi-panel:#FFFFFF; --kfi-sidebar:#EEF3F7;
  --kfi-line:#DCE4EC; --kfi-ink:#142236; --kfi-muted:#657487;
  --kfi-navy:#0B3045; --kfi-green:#16803C; --kfi-blue:#3478D1;
  --kfi-sky:#72B8DC; --kfi-soft:#EAF2F7; --kfi-green-dark:#0B5F31;
  --kfi-sans:'DM Sans',sans-serif; --kfi-display:'Manrope',sans-serif; --kfi-mono:'DM Mono',monospace;
}
html,body,[data-testid="stAppViewContainer"]{background:var(--kfi-bg);color:var(--kfi-ink);font-family:var(--kfi-sans)}
[data-testid="stHeader"]{background:rgba(247,249,251,.94)}
.block-container{padding-top:1.7rem;padding-bottom:3.5rem;max-width:1500px}
[data-testid="stSidebar"]{background:linear-gradient(180deg,#EEF3F7 0%,#F7F9FB 100%);border-right:1px solid var(--kfi-line)}
[data-testid="stSidebar"]>div:first-child{padding-top:1.4rem}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,[data-testid="stSidebar"] label{color:#405368}
[data-testid="stSidebar"] [data-testid="stButton"]>button{width:100%;text-align:left;justify-content:flex-start;padding-left:13px;border-radius:8px;background:#fff;border-color:#D5DFE7;color:#17384E!important}
[data-testid="stSidebar"] [data-testid="stButton"]>button:hover{background:#E7F0F6;border-color:#9BB8CA;transform:translateY(-1px)}
[data-testid="stSidebar"] [data-testid="stAlert"]{border-radius:8px}
[data-testid="stSidebar"] hr{border-color:#DCE4EC;margin:.75rem 0}
.kfi-brand-mark{display:flex;align-items:center;gap:11px;padding:8px 0 15px;border-bottom:1px solid var(--kfi-line);margin-bottom:10px}
.kfi-brand-ball{display:grid;place-items:center;width:42px;height:42px;border-radius:8px;background:var(--kfi-navy);color:#fff;font:800 1.35rem var(--kfi-display)}
.kfi-brand-name{color:var(--kfi-navy);font:800 1.05rem var(--kfi-display);letter-spacing:.12em;line-height:1.1}
.kfi-brand-sub{color:var(--kfi-green);font:600 .55rem var(--kfi-mono);letter-spacing:.08em;margin-top:4px}
.kfi-sidebar-section{color:var(--kfi-green);font:700 .64rem var(--kfi-mono);letter-spacing:.13em;margin:12px 0 8px}
[data-testid="stSidebar"] [data-testid="stSelectbox"] label{color:#405368;font:700 .66rem var(--kfi-mono);letter-spacing:.1em;text-transform:uppercase}
[data-testid="stSidebar"] [data-testid="stSelectbox"] div[data-baseweb="select"]>div{background:#fff;border:1px solid #CBD6E0;border-radius:8px;min-height:44px;box-shadow:0 2px 7px rgba(11,48,69,.035)}
[data-testid="stSidebar"] [data-testid="stSelectbox"] div[data-baseweb="select"] span{color:var(--kfi-navy);font-weight:650}
[data-testid="stSidebar"] [data-testid="stSelectbox"] div[data-baseweb="select"]:focus-within{border-color:var(--kfi-blue);box-shadow:0 0 0 2px rgba(52,120,209,.12)}
.kfi-hero{position:relative;overflow:hidden}
.kfi-hero:after{content:"";position:absolute;right:-48px;top:-100px;width:270px;height:270px;border:1px solid rgba(255,255,255,.12);border-radius:50%;box-shadow:0 0 0 28px rgba(255,255,255,.035),0 0 0 58px rgba(255,255,255,.025)}
.kfi-hero-title,.kfi-hero-copy,.kfi-hero-foot{position:relative;z-index:1}
.kfi-eyebrow{color:var(--kfi-green);font:700 .68rem var(--kfi-mono);letter-spacing:.16em;text-transform:uppercase;margin-bottom:.45rem}
.kfi-subtitle{color:var(--kfi-muted);font-size:.98rem;margin-top:-.55rem}
h1,h2,h3{color:var(--kfi-navy);font-family:var(--kfi-display);letter-spacing:-.035em}
h1{font-weight:800}h2,h3{font-weight:750}
p,li{color:#405368}
.kfi-card{background:linear-gradient(145deg,#fff 0%,#F8FAFC 100%);border:1px solid var(--kfi-line);border-radius:12px;padding:18px 20px;min-height:112px;box-shadow:0 4px 15px rgba(11,48,69,.045)}
.kfi-label{color:var(--kfi-muted);font:600 .68rem var(--kfi-mono);text-transform:uppercase;letter-spacing:.09em}
.kfi-value{color:var(--kfi-navy);font:800 1.72rem var(--kfi-display);margin-top:8px;line-height:1.15}
.kfi-note{color:var(--kfi-muted);font-size:.78rem;margin-top:5px}
[data-testid="stMetric"]{background:#fff;border:1px solid var(--kfi-line);border-radius:11px;padding:14px 16px;box-shadow:0 3px 12px rgba(11,48,69,.035)}
[data-testid="stMetricLabel"]{color:var(--kfi-muted);font-weight:650}
[data-testid="stMetricValue"]{color:var(--kfi-navy);font-family:var(--kfi-display);font-weight:800}
[data-testid="stMetricDelta"]{font-weight:650}
.stButton>button,.stDownloadButton>button{border-radius:7px;border:1px solid #B9C9D5;background:#fff;color:var(--kfi-navy)!important;font-weight:700;min-height:2.65rem;transition:all .16s ease}
.stButton>button p,.stButton>button span,.stDownloadButton>button p,.stDownloadButton>button span{color:var(--kfi-navy)!important}
.stButton>button[kind="primary"],.stButton>button[data-testid="baseButton-primary"]{background:var(--kfi-navy);border-color:var(--kfi-navy);color:#fff!important}
.stButton>button[kind="primary"] p,.stButton>button[kind="primary"] span,.stButton>button[data-testid="baseButton-primary"] p,.stButton>button[data-testid="baseButton-primary"] span{color:#fff!important}
.stButton>button:hover,.stDownloadButton>button:hover{background:#EAF2F7;border-color:var(--kfi-blue);color:var(--kfi-navy)!important;box-shadow:0 5px 14px rgba(11,48,69,.09);transform:translateY(-1px)}
.stButton>button[kind="primary"]:hover,.stButton>button[data-testid="baseButton-primary"]:hover{background:#164B68;border-color:#164B68}
.stButton>button:focus-visible,.stDownloadButton>button:focus-visible{outline:3px solid rgba(52,120,209,.35);outline-offset:2px}
[data-testid="stTextInput"] input,[data-testid="stNumberInput"] input,[data-testid="stDateInput"] input,[data-testid="stSelectbox"] div[data-baseweb="select"]>div{background:#fff;border-color:#CBD6E0;border-radius:5px}
[data-testid="stDataFrame"],[data-testid="stTable"]{border:1px solid var(--kfi-line);border-radius:9px;overflow:hidden}
[data-testid="stExpander"]{background:#fff;border:1px solid var(--kfi-line);border-radius:9px}
[data-testid="stAlert"]{border-radius:8px}
hr{border-color:var(--kfi-line)}
.kfi-hero{background:linear-gradient(112deg,#0B3045 0%,#164B68 68%,#3478D1 100%);border-radius:8px;padding:30px 34px;margin:0 0 1.5rem;color:#fff;box-shadow:0 10px 26px rgba(11,48,69,.13)}
.kfi-hero-kicker{color:#A9D7EA;font:700 .68rem var(--kfi-mono);letter-spacing:.17em}
.kfi-hero-title{color:#fff;font:800 clamp(1.7rem,3vw,2.5rem) var(--kfi-display);letter-spacing:-.045em;margin-top:.65rem}
.kfi-hero-copy{color:#E3EDF4;font-size:.98rem;max-width:720px;margin-top:.55rem;line-height:1.65}
.kfi-hero-foot{color:#B9D9E8;font:600 .65rem var(--kfi-mono);letter-spacing:.08em;margin-top:1.25rem}
.kfi-fixture-card{background:#fff;border:1px solid var(--kfi-line);border-radius:9px;padding:16px 17px;min-height:118px;margin-bottom:12px;box-shadow:0 3px 12px rgba(11,48,69,.045)}
.kfi-fixture-meta{color:var(--kfi-green);font:700 .66rem var(--kfi-mono);letter-spacing:.07em;text-transform:uppercase}
.kfi-fixture-teams{color:var(--kfi-navy);font:800 1rem var(--kfi-display);margin-top:13px;line-height:1.4}
.kfi-fixture-teams span{color:#94A3B8;font-size:.75rem;font-weight:650;padding:0 4px}
.kfi-fixture-time{color:var(--kfi-muted);font-size:.75rem;margin-top:9px}

.kfi-section-intro{color:var(--kfi-muted);font-size:.9rem;line-height:1.6;margin:-.35rem 0 1.1rem;max-width:900px}
.kfi-control-panel{background:#fff;border:1px solid var(--kfi-line);border-radius:11px;padding:15px 17px 5px;margin:0 0 1.2rem;box-shadow:0 3px 12px rgba(11,48,69,.035)}
.kfi-match-banner{display:flex;align-items:center;justify-content:space-between;gap:20px;background:linear-gradient(112deg,#0B3045,#164B68 72%,#3478D1);border-radius:12px;padding:22px 25px;margin:1rem 0;color:#fff}
.kfi-match-team{color:#fff;font:800 clamp(1.05rem,2vw,1.55rem) var(--kfi-display);line-height:1.25}
.kfi-match-side{flex:1;text-align:center}
.kfi-match-side small{display:block;color:#B9D9E8;font:700 .62rem var(--kfi-mono);letter-spacing:.14em;margin-bottom:7px}
.kfi-match-vs{color:#B9D9E8;font:700 .85rem var(--kfi-mono);padding:0 12px}
.kfi-market-panel{background:#fff;border:1px solid var(--kfi-line);border-radius:10px;padding:15px 17px;margin-bottom:12px}
.kfi-market-title{color:var(--kfi-navy);font:800 .9rem var(--kfi-display);margin-bottom:11px}
.kfi-market-row{display:flex;align-items:center;justify-content:space-between;gap:12px;border-bottom:1px solid #EDF1F5;padding:8px 0;color:#405368;font-size:.82rem}
.kfi-market-row:last-child{border-bottom:0}
.kfi-market-value{color:var(--kfi-navy);font:800 .9rem var(--kfi-display);white-space:nowrap}
.kfi-market-track{height:7px;border-radius:8px;background:#E8EEF3;overflow:hidden;margin-top:6px}
.kfi-market-fill{height:100%;border-radius:8px;background:linear-gradient(90deg,#3478D1,#72B8DC)}
@media(max-width:768px){.kfi-match-banner{padding:16px 12px;gap:6px}.kfi-match-vs{padding:0 5px}}


.kfi-overview-intro{display:flex;align-items:flex-start;justify-content:space-between;gap:24px;background:linear-gradient(120deg,#fff 0%,#F0F6FA 100%);border:1px solid var(--kfi-line);border-radius:13px;padding:25px 28px;margin:0 0 1.35rem;box-shadow:0 5px 18px rgba(11,48,69,.045)}
.kfi-overview-heading{font:800 clamp(1.45rem,2.5vw,2.05rem) var(--kfi-display);letter-spacing:-.045em;color:var(--kfi-navy);line-height:1.2}
.kfi-overview-description{color:var(--kfi-muted);font-size:.93rem;line-height:1.6;max-width:720px;margin-top:8px}
.kfi-overview-status{white-space:nowrap;display:flex;align-items:center;gap:8px;color:#17633A;background:#E8F4EC;border:1px solid #CDE5D5;border-radius:30px;padding:7px 11px;font:700 .62rem var(--kfi-mono);letter-spacing:.07em}
.kfi-status-dot{width:7px;height:7px;border-radius:50%;background:#16803C;box-shadow:0 0 0 3px rgba(22,128,60,.12)}
.kfi-shortcut-card{background:#fff;border:1px solid var(--kfi-line);border-radius:10px;padding:16px 16px 12px;min-height:132px;box-shadow:0 3px 12px rgba(11,48,69,.035)}
.kfi-shortcut-kicker{color:var(--kfi-green);font:700 .61rem var(--kfi-mono);letter-spacing:.12em}
.kfi-shortcut-title{color:var(--kfi-navy);font:800 1rem var(--kfi-display);margin-top:9px}
.kfi-shortcut-copy{color:var(--kfi-muted);font-size:.78rem;line-height:1.45;margin-top:6px;min-height:34px}
.kfi-result-row{background:#fff;border:1px solid var(--kfi-line);border-radius:8px;padding:11px 12px;margin-bottom:8px}
.kfi-result-meta{font:600 .62rem var(--kfi-mono);letter-spacing:.04em;color:var(--kfi-muted);text-transform:uppercase;margin-bottom:7px}
.kfi-result-score{display:grid;grid-template-columns:1fr auto 1fr;align-items:center;gap:8px;color:var(--kfi-navy);font-size:.78rem;font-weight:650}
.kfi-result-score strong{font:800 .95rem var(--kfi-display);white-space:nowrap}
.kfi-result-score span:last-child{text-align:right}
.kfi-method-note{background:#F0F5F8;border-left:3px solid var(--kfi-blue);border-radius:4px;padding:13px 16px;color:#536579;font-size:.78rem;line-height:1.55;margin-top:1rem}
.kfi-method-note strong{color:var(--kfi-navy)}
@media(max-width:768px){.kfi-overview-intro{display:block;padding:20px}.kfi-overview-status{display:inline-flex;margin-top:15px}.kfi-result-score{font-size:.69rem}}

@media(max-width:768px){.block-container{padding-top:1rem;padding-left:1rem;padding-right:1rem}.kfi-value{font-size:1.4rem}.kfi-hero{padding:23px 20px}}
@media(prefers-reduced-motion:reduce){*,*:before,*:after{transition:none!important;animation:none!important;scroll-behavior:auto!important}}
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


def format_fixture_kickoff(fixture):
    precision = fixture.get("kickoff_precision")
    value = fixture.get("date")
    if pd.isna(value):
        return "Kick-off TBC"
    if precision == "datetime":
        return value.strftime("%Y-%m-%d %H:%M UTC")
    local_time = fixture.get("kickoff_time_local")
    if precision == "local_time_timezone_unknown" and local_time:
        return f"{value.strftime('%Y-%m-%d')} · {local_time} local time (timezone unverified)"
    return f"{value.strftime('%Y-%m-%d')} · time unavailable"


def build_prediction_record(fixture, forecast, source):
    date_value = str(fixture.get("date", ""))
    precision = fixture.get("kickoff_precision")
    if not precision:
        precision = "datetime" if "T" in date_value and (
            date_value.endswith("Z") or "+" in date_value[10:]
        ) else "date"
    return {
        "prediction_id": str(uuid.uuid4()),
        "fixture_id": int(fixture["fixture_id"]),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "model_version": str(forecast.get("model_version", MODEL_VERSION)),
        "source": source,
        "data_source": fixture.get("data_source", "legacy-or-unknown"),
        "source_url": fixture.get("source_url", ""),
        "competition": fixture.get("league", ""),
        "country": fixture.get("country", ""),
        "fixture_date": date_value[:10],
        "kickoff_utc": date_value if precision == "datetime" else None,
        "kickoff_time_local": fixture.get("kickoff_time_local"),
        "kickoff_precision": precision,
        "home_team": fixture.get("home_team", ""),
        "away_team": fixture.get("away_team", ""),
        "p_home": float(forecast["home_win"]),
        "p_draw": float(forecast["draw"]),
        "p_away": float(forecast["away_win"]),
        "p_over_2_5": float(forecast["over_2_5"]),
        "p_btts_yes": float(forecast["btts_yes"]),
        "expected_home_goals": float(forecast["home_xg_model"]),
        "expected_away_goals": float(forecast["away_xg_model"]),
        "history_n": int(forecast.get("history_n", 0)),
        "model_status": str(forecast.get("model_status", "")),
        "model_family": str(forecast.get("model_family", "")),
        "calibration_status": str(forecast.get("calibration_status", "unknown")),
        "training_cutoff": forecast.get("training_cutoff"),
        "market_availability": forecast.get("market_availability", {}),
    }


@st.cache_data(ttl=90, show_spinner=False)
def get_data():
    return load_fixtures(), load_stats()


# Automatic catalogue refresh is deliberately disabled during Streamlit startup.
# The previous synchronous refresh downloaded many remote season files and checked
# PostgreSQL before the first page render, which could leave the whole dashboard
# waiting on slow network/database requests. Existing saved fixtures load immediately;
# users can refresh explicitly from the Data Operations controls in the sidebar.


fixtures, stat_history = get_data()
if not fixtures.empty:
    raw_dates = fixtures["date"].astype(str)
    if "kickoff_precision" not in fixtures.columns:
        fixtures["kickoff_precision"] = np.where(
            raw_dates.str.contains(r"T.*(?:Z|[+-][0-9]{2}:[0-9]{2})$", regex=True),
            "datetime", "date"
        )
    else:
        missing_precision = fixtures["kickoff_precision"].isna()
        fixtures.loc[missing_precision, "kickoff_precision"] = np.where(
            raw_dates[missing_precision].str.contains(r"T.*(?:Z|[+-][0-9]{2}:[0-9]{2})$", regex=True),
            "datetime", "date"
        )
    if "kickoff_time_local" not in fixtures.columns:
        fixtures["kickoff_time_local"] = None
    if "data_source" not in fixtures.columns:
        fixtures["data_source"] = "legacy-or-unknown"
    fixtures["date"] = pd.to_datetime(fixtures["date"], format="mixed", errors="coerce", utc=True)
    for col in ["fixture_id", "league_id", "home_id", "away_id", "home_goals", "away_goals"]:
        if col in fixtures:
            fixtures[col] = safe_num(fixtures[col])

if st.session_state.get("kfi_pending_workspace"):
    pending_workspace = st.session_state.pop("kfi_pending_workspace")
    st.session_state["kfi_active_workspace"] = pending_workspace
    pending_labels = {
        "Daily predictions": "PREDICTION  ·  Daily predictions",
        "Match intelligence": "INTELLIGENCE  ·  Match intelligence",
        "Competition & team intelligence": "INTELLIGENCE  ·  Competition & team intelligence",
        "Model performance": "RESEARCH  ·  Model performance",
    }
    st.session_state["kfi_workspace_selector"] = pending_labels[pending_workspace]

with st.sidebar:
    st.markdown('<div class="kfi-brand-mark"><span class="kfi-brand-ball">K</span><div><div class="kfi-brand-name">KYALO</div><div class="kfi-brand-sub">FOOTBALL INTELLIGENCE</div></div></div>', unsafe_allow_html=True)
    st.caption("GLOBAL FOOTBALL · ANALYTICS")
    workspace_navigation = {
        "OVERVIEW  ·  Executive overview": "Executive overview",
        "PREDICTION  ·  Daily predictions": "Daily predictions",
        "PREDICTION  ·  Prediction centre": "Prediction centre",
        "PREDICTION  ·  Prediction tracking": "Prediction tracking",
        "INTELLIGENCE  ·  Match intelligence": "Match intelligence",
        "INTELLIGENCE  ·  Competition & team intelligence": "Competition & team intelligence",
        "RESEARCH  ·  Scientific laboratory": "Scientific laboratory",
        "RESEARCH  ·  Model validation": "Model validation",
        "RESEARCH  ·  Model performance": "Model performance",
        "GOVERNANCE  ·  Data quality": "Data quality",
    }
    current_page = st.session_state.get("kfi_active_workspace", "Executive overview")
    current_label = next((label for label, target in workspace_navigation.items() if target == current_page), "OVERVIEW  ·  Executive overview")
    selected_label = st.selectbox(
        "WORKSPACE",
        list(workspace_navigation.keys()),
        index=list(workspace_navigation.keys()).index(current_label),
        key="kfi_workspace_selector",
        help="Choose a workspace. Modules are grouped by their primary task.",
    )
    page = workspace_navigation[selected_label]
    st.session_state["kfi_active_workspace"] = page
    st.caption("Use the workspace menu to move between forecasting, intelligence and research.")
    st.markdown('<div class="kfi-sidebar-section">DATA OPERATIONS</div>', unsafe_allow_html=True)
    st.divider()
    st.subheader("Data operations")
    sync_day = st.date_input("Fixture date", value=date.today())
    timezone = st.text_input("Timezone", "Africa/Nairobi")
    if st.button("↻  Import / refresh fixture catalogue", use_container_width=True):
        try:
            with st.spinner("Importing available season fixtures and recent results from configured providers…"):
                count = sync_fixture_catalog()
            get_data.clear()
            st.success(f"Fixture catalogue refreshed: {count:,} records retrieved from the configured current-season datasets.")
            st.session_state["kfi_catalog_import_report"] = getattr(ingest_module, "get_last_catalog_report", lambda: {})()
            st.rerun()
        except Exception as exc:
            st.error(f"Fixture import failed: {exc}")
    if st.button("Synchronise selected date only", use_container_width=True):
        try:
            with st.spinner("Checking configured providers for the selected date…"):
                count = sync_date(sync_day.isoformat(), timezone)
            get_data.clear()
            if count:
                st.success(f"{count:,} fixtures retrieved for {sync_day.isoformat()}.")
            else:
                st.warning(f"No fixtures were listed for {sync_day.isoformat()}. The existing catalogue was not cleared.")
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
                if n_fix == 0 and n_stats == 0:
                    st.info(
                        "No team-specific history endpoint is available in the configured providers. "
                        "The existing stored fixture catalogue remains available for team form and "
                        "historical analysis; no duplicate catalogue download was performed."
                    )
                else:
                    st.success(f"{n_fix} additional historical fixtures; {n_stats} team-stat rows.")
                st.caption("Team-specific history and match statistics are fetched only from providers that expose those endpoints. Missing provider data is not treated as zero.")
                st.rerun()
        except Exception as exc:
            st.error(str(exc))
    st.caption("Saved fixture data loads on startup. Use the refresh control above to update the catalogue.")
    import_report = st.session_state.get("kfi_catalog_import_report")
    if import_report:
        with st.expander("Last catalogue import diagnostics", expanded=True):
            if import_report.get("providers"):
                st.dataframe(pd.DataFrame(import_report["providers"]), use_container_width=True, hide_index=True)
            if import_report.get("provider_errors"):
                st.warning("One or more providers failed: " + " | ".join(import_report["provider_errors"]))
    st.divider()
    st.caption("DATA STATUS")
    active_sources = configured_provider_names()
    st.write("Configured sources: **" + (", ".join(active_sources) if active_sources else "None") + "**")
    st.write(f"Fixtures stored: **{len(fixtures):,}**")
    st.write(f"Statistics rows: **{len(stat_history):,}**")
    st.caption("KFI · Research build 0.2")


workspace_content = {
    "Daily predictions": ("PREDICTION DESK", "Daily predictions", "Explore upcoming fixtures through transparent probability forecasts and goal-market estimates."),
    "Prediction centre": ("MATCH FORECASTING", "Prediction centre", "Analyse an individual fixture, inspect model outputs and save a timestamped forecast."),
    "Prediction tracking": ("FORECAST AUDIT", "Prediction tracking", "Track saved forecasts against completed results and evaluate performance over time."),
    "Executive overview": ("PLATFORM OVERVIEW", "Executive overview", "A concise view of football coverage, competition activity, model outputs and data readiness."),
    "Match intelligence": ("FIXTURE RESEARCH", "Match intelligence", "Investigate team form, head-to-head context and pre-match indicators without temporal leakage."),
    "Competition & team intelligence": ("TEAM ANALYTICS", "Competition & team intelligence", "Compare competitions, team performance, venue effects and estimated team strength."),
    "Scientific laboratory": ("RESEARCH WORKSPACE", "Scientific laboratory", "Explore statistical distributions, model assumptions and analytical diagnostics."),
    "Model validation": ("OUT-OF-SAMPLE EVALUATION", "Model validation", "Evaluate forecasts chronologically using proper scoring rules and transparent test windows."),
    "Model performance": ("CALIBRATION & BENCHMARKING", "Model performance", "Compare model variants, inspect reliability and assess calibration on later holdout data."),
    "Data quality": ("DATA GOVERNANCE", "Data quality", "Inspect provider coverage, provenance, missingness, freshness and kickoff-time precision."),
}
hero_kicker, hero_title, hero_copy = workspace_content[page]
st.markdown(
    f'<section class="kfi-hero"><div class="kfi-hero-kicker">{hero_kicker}</div><div class="kfi-hero-title">{hero_title}</div><div class="kfi-hero-copy">{hero_copy}</div><div class="kfi-hero-foot">KYALO FOOTBALL INTELLIGENCE / DATA-LED FOOTBALL ANALYSIS</div></section>',
    unsafe_allow_html=True,
)

if fixtures.empty:
    st.info("The analytical workspace is ready. OpenFootball is enabled as the default no-token data source. Add a football-data.org token for additional competition coverage, then synchronise fixtures from the sidebar.")
    st.code('FOOTBALL_DATA_TOKEN = "your-private-token"', language="toml")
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
team_logo_registry = build_team_logo_registry(fixtures)

@st.cache_data(ttl=86400, show_spinner=False)
def load_external_team_crests(competition_seasons):
    return pd.DataFrame(fetch_team_crest_registry(competition_seasons))

# OpenFootball intentionally supplies no crest metadata. Enrich exact team-name
# matches from football-data.org where the configured token/competition allows it.
_competition_code_map = {
    "premier league": "PL", "championship": "ELC", "la liga": "PD",
    "serie a": "SA", "bundesliga": "BL1", "ligue 1": "FL1",
    "eredivisie": "DED", "primeira liga": "PPL",
}
_crest_requests = set()
for _row in fixtures[["league", "season"]].dropna().drop_duplicates().itertuples(index=False):
    _league_name = str(_row.league).lower()
    _code = next((code for label, code in _competition_code_map.items() if label in _league_name), None)
    _season_text = str(_row.season)
    _season_start = _season_text[:4]
    if _code and _season_start.isdigit():
        _crest_requests.add((_code, int(_season_start)))
_external_crests = load_external_team_crests(tuple(sorted(_crest_requests)))
if not _external_crests.empty:
    team_logo_registry = pd.concat(
        [team_logo_registry, _external_crests], ignore_index=True
    ).drop_duplicates(subset=["Normalized key"], keep="first")

upcoming = fixtures[fixtures["status"].astype(str).str.upper().isin(["NS", "TBD", "PST"])].copy()
countries = fixtures["country"].dropna().nunique() if "country" in fixtures else 0
leagues = fixtures["league"].dropna().nunique() if "league" in fixtures else 0



if page == "Daily predictions":
    st.markdown('<div class="kfi-eyebrow">FORECAST DISCOVERY / DAILY SLATE</div>', unsafe_allow_html=True)
    st.subheader("Daily predictions")
    st.markdown('<div class="kfi-section-intro">Build a slate of upcoming match forecasts, compare probability estimates across markets and save timestamped snapshots for later evaluation.</div>', unsafe_allow_html=True)
    if upcoming.empty:
        st.info("No upcoming fixtures are currently stored. Use the data synchronisation controls in the sidebar to load fixtures.")
        st.stop()

    future = upcoming[upcoming["date"].notna()].copy()
    if future.empty:
        st.warning("Upcoming fixture records do not contain usable dates.")
        st.stop()

    available_dates = sorted(future["date"].dt.date.unique().tolist())
    default_date = next((d for d in available_dates if d >= date.today()), available_dates[0])
    with st.container(border=True):
        date_col, country_col, comp_col = st.columns([1, 1.2, 1.6])
        with date_col:
            selected_day = st.date_input("Fixture date", value=default_date, key="daily_prediction_date")
        daily_fixtures = future[future["date"].dt.date == selected_day].copy()
        with country_col:
            country_options = ["All countries"] + sorted(daily_fixtures["country"].dropna().astype(str).unique().tolist())
            selected_country = st.selectbox("Country", country_options, key="daily_country")
        with comp_col:
            competition_options = ["All competitions"] + sorted(daily_fixtures["league"].dropna().astype(str).unique().tolist())
            selected_competition = st.selectbox("Competition", competition_options, key="daily_competition")
        time_col, market_col, history_col, limit_col = st.columns([1.2, 1.5, 1.4, 1])
        with time_col:
            kickoff_window = st.selectbox(
                "Recorded kick-off",
                ["All times", "Before 12:00", "12:00–17:59", "18:00 onwards", "Time unavailable"],
                key="daily_kickoff_window",
                help="Uses the kick-off time recorded by the data provider. Midnight-only timestamps are treated as time unavailable.",
            )
        market_labels = {
            "Home win (1)": "home_win", "Draw (X)": "draw", "Away win (2)": "away_win",
            "Over 1.5 goals": "over_1_5", "Over 2.5 goals": "over_2_5", "Over 3.5 goals": "over_3_5",
            "Under 2.5 goals": "under_2_5", "BTTS — Yes": "btts_yes", "BTTS — No": "btts_no",
            "Double chance — 1X": "home_or_draw", "Double chance — X2": "away_or_draw",
            "Double chance — 12": "home_or_away",
        }
        with market_col:
            selected_market = st.selectbox("Rank predictions by market", list(market_labels), key="daily_market")
        with history_col:
            minimum_history = st.select_slider("Minimum prior competition matches", options=[0, 5, 10, 20, 30, 50, 75, 100], value=0)
        with limit_col:
            max_fixtures = st.slider("Maximum fixtures", min_value=5, max_value=100, value=min(40, max(5, len(daily_fixtures))), step=5)
        selected_prediction_types = st.multiselect(
            "Prediction types to display",
            options=list(market_labels),
            default=list(market_labels),
            key="daily_prediction_types",
            help="Choose the markets to show in the results table. The ranking market above remains the basis for sorting fixtures.",
        )
        quality_col, probability_col, evidence_col = st.columns([1.1, 1.1, 2])
        with quality_col:
            display_min_history = st.select_slider(
                "Minimum evidence matches",
                options=[0, 5, 10, 20, 30, 50, 75, 100],
                value=0,
                key="daily_display_min_history",
                help="Filters forecasts by the number of earlier completed matches used as historical evidence.",
            )
        with probability_col:
            minimum_probability = st.slider(
                "Minimum selected-market probability",
                min_value=0, max_value=95, value=0, step=5,
                key="daily_min_probability",
                help="Filters by the probability of the market selected above. This is not a betting-value threshold.",
            )
        evidence_options = [
            "Strong history (30+)",
            "Moderate history (10–29)",
            "Limited history (1–9)",
            "League baseline (0)",
        ]
        with evidence_col:
            selected_evidence_tiers = st.multiselect(
                "Evidence quality",
                options=evidence_options,
                default=evidence_options,
                key="daily_evidence_tiers",
                help="Evidence tiers describe historical sample depth, not calibrated model confidence.",
            )
    if selected_country != "All countries":
        daily_fixtures = daily_fixtures[daily_fixtures["country"].astype(str) == selected_country]
    if selected_competition != "All competitions":
        daily_fixtures = daily_fixtures[daily_fixtures["league"] == selected_competition]
    if kickoff_window != "All times":
        recorded_hour = daily_fixtures["date"].dt.hour
        has_recorded_time = (recorded_hour != 0) | (daily_fixtures["date"].dt.minute != 0)
        if kickoff_window == "Time unavailable":
            daily_fixtures = daily_fixtures[~has_recorded_time]
        elif kickoff_window == "Before 12:00":
            daily_fixtures = daily_fixtures[has_recorded_time & (recorded_hour < 12)]
        elif kickoff_window == "12:00–17:59":
            daily_fixtures = daily_fixtures[has_recorded_time & recorded_hour.between(12, 17)]
        elif kickoff_window == "18:00 onwards":
            daily_fixtures = daily_fixtures[has_recorded_time & (recorded_hour >= 18)]
    if daily_fixtures.empty:
        st.info("No stored fixtures for this date and competition. Synchronise this date from the sidebar.")
        st.stop()


    if st.button("Generate daily predictions", type="primary", use_container_width=True):
        records = []
        tracking_records = []
        skipped_history = []
        modelling_errors = []
        stat_context_all = pd.DataFrame()
        if not stat_history.empty and "fixture_id" in stat_history.columns:
            stat_context_all = stat_history.merge(
                fixtures[["fixture_id", "date", "league_id", "kickoff_precision"]].drop_duplicates("fixture_id"),
                on="fixture_id", how="left"
            )
        with st.spinner("Estimating probabilities for the selected fixtures…"):
            for _, fixture_row in daily_fixtures.sort_values("date").head(max_fixtures).iterrows():
                fixture = fixture_row.to_dict()
                prior = completed[
                    (completed["league_id"] == fixture.get("league_id"))
                    & prior_fixture_mask(completed, fixture)
                    & (completed["fixture_id"] != fixture["fixture_id"])
                ].copy()
                if len(prior) < minimum_history:
                    skipped_history.append({
                        "Fixture": f'{fixture.get("home_team", "Home")} vs {fixture.get("away_team", "Away")}',
                        "Competition": fixture.get("league", ""),
                        "Available prior matches": len(prior),
                        "Required": minimum_history,
                        "Reason": "Below selected minimum history",
                    })
                    continue
                if stat_context_all.empty:
                    fixture_stats = stat_history
                else:
                    fixture_stats = stat_context_all[
                        prior_fixture_mask(stat_context_all, fixture)
                        & (stat_context_all["league_id"] == fixture.get("league_id"))
                    ].drop(columns=["date", "league_id"], errors="ignore")
                try:
                    estimate = predict_match(fixture, prior, fixture_stats)
                    tracking_records.append(build_prediction_record(fixture, estimate, "Daily predictions"))
                    records.append({
                        "fixture_id": int(fixture["fixture_id"]),
                        "Kick-off": format_fixture_kickoff(fixture),
                        "Competition": fixture.get("league", ""),
                        "Country": fixture.get("country", ""),
                        "Home": fixture.get("home_team", ""),
                        "Away": fixture.get("away_team", ""),
                        "Home win": estimate["home_win"],
                        "Draw": estimate["draw"],
                        "Away win": estimate["away_win"],
                        "Over 2.5": estimate["over_2_5"],
                        "BTTS Yes": estimate["btts_yes"],
                        "1X": estimate["home_or_draw"],
                        "X2": estimate["away_or_draw"],
                        "Expected goals": f'{estimate["home_xg_model"]:.2f} - {estimate["away_xg_model"]:.2f}',
                        "Prior matches": estimate["history_n"],
                        "History status": ("No prior competition matches — league baseline only" if len(prior) == 0 else ("Limited sample" if len(prior) < 10 else "Historical team data available")),
                    })
                except Exception as exc:
                    modelling_errors.append({
                        "Fixture": f'{fixture.get("home_team", "Home")} vs {fixture.get("away_team", "Away")}',
                        "Competition": fixture.get("league", ""),
                        "Prior matches": len(prior),
                        "Error": f"{type(exc).__name__}: {exc}",
                    })
                    continue
        daily_result = pd.DataFrame(records)
        if daily_result.empty:
            st.warning("No forecasts were generated for the selected fixture slate.")
            if skipped_history:
                st.info(f"{len(skipped_history)} fixture(s) were excluded because they had fewer than {minimum_history} prior completed matches in the same competition.")
                st.dataframe(pd.DataFrame(skipped_history), hide_index=True, use_container_width=True)
            if modelling_errors:
                st.error(f"{len(modelling_errors)} fixture(s) reached the model but failed during estimation. Review the technical diagnostics below.")
                st.dataframe(pd.DataFrame(modelling_errors), hide_index=True, use_container_width=True)
            if not skipped_history and not modelling_errors:
                st.info("No fixture produced a forecast. Check that selected fixtures have valid team identifiers, competition IDs and dates, and that completed results are available before kick-off.")
            st.caption("The model uses only completed matches available before each fixture's kick-off. It does not substitute future results or silently combine unrelated competitions.")
        else:
            if skipped_history or modelling_errors:
                with st.expander("Generation diagnostics", expanded=False):
                    if skipped_history:
                        st.caption(f"{len(skipped_history)} fixture(s) were below the selected history threshold.")
                        st.dataframe(pd.DataFrame(skipped_history), hide_index=True, use_container_width=True)
                    if modelling_errors:
                        st.caption(f"{len(modelling_errors)} fixture(s) failed during estimation.")
                        st.dataframe(pd.DataFrame(modelling_errors), hide_index=True, use_container_width=True)
            daily_result["Selected market probability"] = daily_result[market_labels[selected_market]]
            daily_result = daily_result.sort_values("Selected market probability", ascending=False).reset_index(drop=True)
            daily_result.insert(0, "Rank", np.arange(1, len(daily_result) + 1))
            st.session_state["kfi_daily_predictions"] = daily_result
            st.session_state["kfi_daily_market"] = selected_market
            st.session_state["kfi_daily_tracking_records"] = tracking_records

    daily_result = st.session_state.get("kfi_daily_predictions")
    if daily_result is not None and not daily_result.empty and st.session_state.get("kfi_daily_market") == selected_market:
        daily_result = daily_result.copy()
        daily_result["Evidence quality"] = np.select(
            [
                daily_result["Prior matches"].ge(30),
                daily_result["Prior matches"].between(10, 29),
                daily_result["Prior matches"].between(1, 9),
                daily_result["Prior matches"].eq(0),
            ],
            [
                "Strong history (30+)",
                "Moderate history (10–29)",
                "Limited history (1–9)",
                "League baseline (0)",
            ],
            default="Unclassified",
        )
        filtered_result = daily_result[
            (daily_result["Prior matches"] >= display_min_history)
            & (daily_result["Selected market probability"] >= minimum_probability / 100)
            & (daily_result["Evidence quality"].isin(selected_evidence_tiers))
        ].copy()
        st.markdown("### Ranked probability estimates")
        st.caption(
            f"Showing {len(filtered_result):,} of {len(daily_result):,} generated forecasts after evidence and probability filters. "
            "Evidence quality measures historical sample depth; it is not a calibrated confidence rating."
        )
        if filtered_result.empty:
            st.info("No forecasts match the current filters. Reduce the evidence or probability threshold, or select more evidence tiers.")
        else:
            top = filtered_result.iloc[0]
            a, b, c = st.columns(3)
            a.metric("Fixtures analysed", f"{len(filtered_result):,}")
            b.metric("Highest selected-market probability", f'{top["Selected market probability"]:.1%}')
            c.metric("Median prior-match sample", f'{filtered_result["Prior matches"].median():.0f}')
            if (filtered_result["Prior matches"] == 0).any():
                st.warning("Some forecasts have no earlier completed matches in their competition. These use generic league baseline goal rates and should be treated as exploratory, not team-informed forecasts.")
            daily_lookup = future.set_index("fixture_id", drop=False)
            card_rows = filtered_result.head(12)
            st.markdown("#### Fixture cards")
            for card_start in range(0, len(card_rows), 3):
                card_cols = st.columns(3)
                for col, (_, forecast_row) in zip(card_cols, card_rows.iloc[card_start:card_start + 3].iterrows()):
                    with col:
                        source_match = daily_lookup.loc[forecast_row["fixture_id"]]
                        st.markdown(f'<div class="kfi-fixture-card"><div class="kfi-fixture-meta">{forecast_row["Competition"]}</div>', unsafe_allow_html=True)
                        home_logo_col, teams_col, away_logo_col = st.columns([1, 3, 1], vertical_alignment="center")
                        with home_logo_col:
                            render_team_crest(forecast_row["Home"], source_match.get("home_logo"), width=38)
                        with teams_col:
                            st.markdown(f'<div class="kfi-fixture-teams" style="text-align:center">{forecast_row["Home"]} <span>vs</span> {forecast_row["Away"]}</div><div class="kfi-fixture-time" style="text-align:center">{forecast_row["Kick-off"]}</div>', unsafe_allow_html=True)
                        with away_logo_col:
                            render_team_crest(forecast_row["Away"], source_match.get("away_logo"), width=38)
                        st.metric(selected_market, f'{forecast_row["Selected market probability"]:.1%}')
                        st.markdown('</div>', unsafe_allow_html=True)
            market_result_columns = {
                "Home win (1)": "Home win", "Draw (X)": "Draw", "Away win (2)": "Away win",
                "Over 1.5 goals": "Over 1.5", "Over 2.5 goals": "Over 2.5",
                "Over 3.5 goals": "Over 3.5", "Under 2.5 goals": "Under 2.5",
                "BTTS — Yes": "BTTS Yes", "BTTS — No": "BTTS No",
                "Double chance — 1X": "1X", "Double chance — X2": "X2",
                "Double chance — 12": "12",
            }
            visible_market_columns = [
                market_result_columns[label] for label in selected_prediction_types
                if market_result_columns[label] in filtered_result.columns
            ]
            fixed_result_columns = [
                "Rank", "Kick-off", "Competition", "Country", "Home", "Away",
                "Selected market probability", "Expected goals", "Prior matches", "Evidence quality", "History status",
            ]
            display_columns = [column for column in fixed_result_columns + visible_market_columns
                               if column in filtered_result.columns]
            st.dataframe(
                filtered_result[display_columns].style.format({
                    column: "{:.1%}" for column in
                    ["Home win", "Draw", "Away win", "Over 1.5", "Over 2.5", "Over 3.5",
                     "Under 2.5", "BTTS Yes", "BTTS No", "1X", "X2", "12",
                     "Selected market probability"] if column in display_columns
                }),
                hide_index=True, use_container_width=True
            )
            saved_daily_records = st.session_state.get("kfi_daily_tracking_records", [])
            if saved_daily_records and st.button("Save these forecasts to Prediction tracking", type="primary", use_container_width=True):
                saved_count = save_prediction_records(saved_daily_records)
                st.success(f"{saved_count:,} forecast snapshots saved to the tracking ledger.")
            st.download_button(
                "Download filtered daily predictions (CSV)",
                filtered_result.to_csv(index=False),
                file_name=f"kfi_predictions_filtered_{selected_day.isoformat()}.csv",
                mime="text/csv", use_container_width=True
            )
        st.caption("Ranking uses raw model probability, not calibrated confidence or bookmaker value. Filters change the displayed slate; the original generated forecast snapshots remain available for tracking.")
    else:
        st.info("Select the date, competition, market and minimum history, then choose Generate daily predictions.")

elif page == "Prediction centre":
    st.markdown('<div class="kfi-eyebrow">FIXTURE FORECAST / PROBABILITY ANALYSIS</div>', unsafe_allow_html=True)
    st.subheader("Match prediction centre")
    st.markdown('<div class="kfi-section-intro">Select a fixture to inspect the model forecast, goal expectations and available secondary markets. Every probability is an estimate, not a guarantee.</div>', unsafe_allow_html=True)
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
        prior_matches = completed[(completed["league_id"] == selected_match.get("league_id")) & prior_fixture_mask(completed, selected_match) & (completed["fixture_id"] != selected_fixture_id)].copy()
        if not stat_history.empty and "fixture_id" in stat_history.columns:
            prediction_stats = stat_history.merge(fixtures[["fixture_id", "date", "league_id", "kickoff_precision"]].drop_duplicates("fixture_id"), on="fixture_id", how="left")
            prediction_stats = prediction_stats[prior_fixture_mask(prediction_stats, selected_match) & (prediction_stats["league_id"] == selected_match.get("league_id"))].drop(columns=["date", "league_id"], errors="ignore")
        else:
            prediction_stats = stat_history
        try:
            forecast = predict_match(selected_match, prior_matches, prediction_stats)
        except Exception as exc:
            st.error(f"This match could not be modelled: {exc}")
            st.stop()
        # Fixture identity panel: render team crests separately from text so
        # unavailable provider logos never break the forecast view.
        st.markdown('<div class="kfi-match-banner">', unsafe_allow_html=True)
        home_col, versus_col, away_col = st.columns([2, 1, 2], vertical_alignment="center")
        with home_col:
            render_team_crest(selected_match.get("home_team"), selected_match.get("home_logo"), width=82)
            st.markdown(f'<div class="kfi-match-team">{selected_match["home_team"]}</div><small>HOME</small>', unsafe_allow_html=True)
        with versus_col:
            st.markdown('<div class="kfi-match-vs" style="text-align:center;font-size:1.15rem">VS</div>', unsafe_allow_html=True)
        with away_col:
            render_team_crest(selected_match.get("away_team"), selected_match.get("away_logo"), width=82)
            st.markdown(f'<div class="kfi-match-team">{selected_match["away_team"]}</div><small>AWAY</small>', unsafe_allow_html=True)
        st.markdown('</div>', unsafe_allow_html=True)
        if selected_match.get("league_logo"):
            render_remote_logo(selected_match.get("league_logo"), width=34)
        st.caption(f"{selected_match.get('league', 'Competition')} · {selected_match.get('country', '')} · {format_fixture_kickoff(selected_match)}")
        cutoff_label = forecast.get("training_cutoff") or "not available"
        st.caption(
            f"Model {forecast.get('model_version', MODEL_VERSION)} · "
            f"{forecast.get('model_family', 'model specification unavailable')} · "
            f"training data through {cutoff_label} · "
            "probabilities are not calibrated"
        )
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
        outcome_fig = go.Figure()
        outcome_fig.add_trace(go.Bar(name="Home win", x=[forecast["home_win"]], y=["1X2"], orientation="h", marker_color="#0B3045"))
        outcome_fig.add_trace(go.Bar(name="Draw", x=[forecast["draw"]], y=["1X2"], orientation="h", marker_color="#72B8DC"))
        outcome_fig.add_trace(go.Bar(name="Away win", x=[forecast["away_win"]], y=["1X2"], orientation="h", marker_color="#16803C"))
        outcome_fig.update_layout(barmode="stack", height=105, margin=dict(l=4,r=4,t=8,b=8), xaxis=dict(range=[0,1],tickformat=".0%",showgrid=False), yaxis=dict(visible=False), legend=dict(orientation="h",y=1.35,x=0), showlegend=True)
        st.plotly_chart(outcome_fig, use_container_width=True, config={"displayModeBar": False})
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
        xg_fig = go.Figure()
        xg_fig.add_trace(go.Bar(name=selected_match["home_team"], x=[forecast["home_xg_model"]], y=["Expected goals"], orientation="h", marker_color="#0B3045"))
        xg_fig.add_trace(go.Bar(name=selected_match["away_team"], x=[forecast["away_xg_model"]], y=["Expected goals"], orientation="h", marker_color="#72B8DC"))
        xg_fig.update_layout(barmode="group", height=145, margin=dict(l=8,r=8,t=8,b=8), xaxis_title="Modelled expected goals", yaxis=dict(visible=False), legend=dict(orientation="h",y=1.18,x=0), showlegend=True)
        st.plotly_chart(xg_fig, use_container_width=True, config={"displayModeBar": False})
        st.write(f"**Most likely scorelines:** {forecast['top_scores']}")
        st.markdown("#### Additional markets")
        c1, c2, c3 = st.columns(3)
        c1.metric("Expected total corners", "Not enough data" if forecast["expected_corners"] is None else f"{forecast['expected_corners']:.1f}")
        c2.metric("Expected yellow cards", "Not enough data" if forecast["expected_yellow_cards"] is None else f"{forecast['expected_yellow_cards']:.1f}")
        c3.metric("Expected red cards", "Not enough data" if forecast["expected_red_cards"] is None else f"{forecast['expected_red_cards']:.2f}")
        if st.button("Save forecast to Prediction tracking", type="primary", use_container_width=True):
            snapshot = build_prediction_record(selected_match, forecast, "Prediction centre")
            saved_count = save_prediction_records([snapshot])
            st.success(f"Forecast snapshot saved to the tracking ledger ({saved_count} record).")
        st.download_button("Download this match prediction", pd.DataFrame([forecast]).drop(columns=["score_matrix"], errors="ignore").to_csv(index=False), file_name=f"kfi_prediction_{selected_fixture_id}.csv", mime="text/csv", use_container_width=True)
        with st.expander("How should I interpret these predictions?"):
            st.write("Each percentage is an estimated probability based on earlier matches in the same competition. A 60% estimate is not a guarantee; it represents the model probability under its assumptions.")
            st.write("The current goal model is a research baseline and is not yet calibrated against a sufficiently large independent test set. Corners and cards appear only when enough historical statistics are available. Missing provider data is not treated as zero.")
            st.write("The highest probability is not a guaranteed selection or proof of bookmaker value. Value assessment requires current odds and a validated probability model.")

elif page == "Prediction tracking":
    st.markdown('<div class="kfi-eyebrow">FORECAST AUDIT / OUTCOME MONITORING</div>', unsafe_allow_html=True)
    st.subheader("Prediction results and tracking centre")
    st.markdown('<div class="kfi-section-intro">Monitor saved forecast snapshots, reconcile completed results and evaluate historical probability quality using Brier score, log loss and accuracy.</div>', unsafe_allow_html=True)
    ledger = load_prediction_records()
    if ledger.empty:
        st.info("No forecasts have been saved yet. Generate forecasts in Daily predictions or Prediction centre, then save them to begin tracking.")
    else:
        settled_count = int(ledger.get("actual_1x2", pd.Series(index=ledger.index, dtype=object)).notna().sum())
        pending_count = len(ledger) - settled_count
        k1, k2, k3, k4 = st.columns(4)
        k1.metric("Saved forecasts", f"{len(ledger):,}")
        k2.metric("Settled forecasts", f"{settled_count:,}")
        k3.metric("Awaiting results", f"{pending_count:,}")
        k4.metric("Distinct fixtures", f'{ledger["fixture_id"].nunique():,}')
        if st.button("Reconcile completed fixture results", type="primary", use_container_width=True):
            updated = reconcile_prediction_records(fixtures)
            st.success(f"{updated:,} newly settled forecast records reconciled.")
            st.rerun()

        ledger = load_prediction_records()
        if not ledger.empty:
            settled = ledger[ledger["actual_1x2"].notna()].copy()
            if not settled.empty:
                st.markdown("### Historical forecast performance")
                competition_options = ["All competitions"] + sorted(settled["competition"].dropna().astype(str).unique().tolist())
                selected_tracking_comp = st.selectbox("Competition filter", competition_options, key="tracking_competition")
                if selected_tracking_comp != "All competitions":
                    settled = settled[settled["competition"].astype(str) == selected_tracking_comp]

                market_rows = []
                for _, row in settled.iterrows():
                    actual = str(row["actual_1x2"])
                    p = np.clip(np.array([row["p_home"], row["p_draw"], row["p_away"]], dtype=float), 1e-12, 1.0)
                    p = p / p.sum()
                    actual_id = {"Home": 0, "Draw": 1, "Away": 2}[actual]
                    y = np.eye(3)[actual_id]
                    market_rows.append({
                        "Market": "1X2", "Prediction ID": row["prediction_id"],
                        "Model": row["model_version"], "Competition": row["competition"],
                        "Correct": int(np.argmax(p) == actual_id),
                        "Brier": float(np.mean((p-y)**2)),
                        "Log loss": float(-np.log(p[actual_id])),
                    })
                    for market, probability_col, actual_col in [
                        ("Over 2.5 goals", "p_over_2_5", "actual_over_2_5"),
                        ("BTTS — Yes", "p_btts_yes", "actual_btts_yes"),
                    ]:
                        if pd.notna(row.get(actual_col)) and pd.notna(row.get(probability_col)):
                            prob = float(np.clip(row[probability_col], 1e-12, 1-1e-12))
                            observed = int(bool(row[actual_col]))
                            market_rows.append({
                                "Market": market, "Prediction ID": row["prediction_id"],
                                "Model": row["model_version"], "Competition": row["competition"],
                                "Correct": int((prob >= 0.5) == bool(observed)),
                                "Brier": float((prob-observed)**2),
                                "Log loss": float(-(observed*np.log(prob)+(1-observed)*np.log(1-prob))),
                            })
                metrics_frame = pd.DataFrame(market_rows)
                if not metrics_frame.empty:
                    metrics_summary = metrics_frame.groupby(["Market", "Model"], as_index=False).agg(
                        Forecasts=("Prediction ID", "nunique"),
                        Accuracy=("Correct", "mean"),
                        Brier=("Brier", "mean"),
                        Log_loss=("Log loss", "mean"),
                    )
                    st.dataframe(metrics_summary.style.format({
                        "Accuracy": "{:.1%}", "Brier": "{:.4f}", "Log_loss": "{:.4f}"
                    }), hide_index=True, use_container_width=True)
                    st.caption("For 1X2, Brier is the mean multiclass squared error across three outcomes. Binary-market accuracy uses a 50% probability threshold; Brier and log loss evaluate the full probability estimate. Small samples are descriptive only.")

                    st.markdown("### 1X2 probability calibration")
                    calibration_rows = []
                    for _, row in settled.iterrows():
                        probs = np.clip(np.array([row["p_home"], row["p_draw"], row["p_away"]], dtype=float), 0.0, 1.0)
                        if not np.isfinite(probs).all() or probs.sum() <= 0:
                            continue
                        probs = probs / probs.sum()
                        actual_id = {"Home": 0, "Draw": 1, "Away": 2}.get(str(row["actual_1x2"]))
                        if actual_id is None:
                            continue
                        calibration_rows.append({
                            "Confidence": float(probs.max()),
                            "Correct": int(int(np.argmax(probs)) == actual_id),
                        })
                    calibration = pd.DataFrame(calibration_rows)
                    if len(calibration) >= 5:
                        calibration["Confidence band"] = pd.cut(
                            calibration["Confidence"],
                            bins=[0, .2, .4, .6, .8, 1.000001],
                            labels=["0–20%", "20–40%", "40–60%", "60–80%", "80–100%"],
                            include_lowest=True,
                        )
                        reliability = calibration.groupby("Confidence band", observed=False).agg(
                            Forecasts=("Correct", "size"),
                            Mean_confidence=("Confidence", "mean"),
                            Observed_accuracy=("Correct", "mean"),
                        ).dropna().reset_index()
                        if not reliability.empty:
                            reliability["Mean confidence"] = reliability["Mean_confidence"]
                            reliability["Observed accuracy"] = reliability["Observed_accuracy"]
                            fig_cal = px.scatter(
                                reliability, x="Mean confidence", y="Observed accuracy",
                                size="Forecasts", hover_data=["Confidence band", "Forecasts"],
                                title="Top-outcome confidence vs observed accuracy",
                                range_x=[0, 1], range_y=[0, 1],
                            )
                            fig_cal.add_trace(go.Scatter(
                                x=[0, 1], y=[0, 1], mode="lines",
                                name="Ideal calibration", line={"dash": "dash"},
                            ))
                            fig_cal.update_layout(height=360, xaxis_tickformat=".0%", yaxis_tickformat=".0%")
                            st.plotly_chart(fig_cal, use_container_width=True)
                            st.caption("Top-outcome calibration groups each settled 1X2 forecast by its highest class probability. Points above or below the diagonal indicate under- or over-confidence. Empty confidence bands are omitted; interpret cautiously with small samples.")
                            st.dataframe(reliability[["Confidence band", "Forecasts", "Mean confidence", "Observed accuracy"]].style.format({
                                "Mean confidence": "{:.1%}", "Observed accuracy": "{:.1%}"
                            }), hide_index=True, use_container_width=True)
                    else:
                        st.info("At least five settled 1X2 forecasts are required to display the calibration diagnostic.")
                    st.markdown("### Performance by market")
                    market_choice = st.selectbox("Market", metrics_summary["Market"].tolist(), key="tracking_market")
                    chart_data = metrics_frame[metrics_frame["Market"] == market_choice]
                    st.dataframe(chart_data.head(100), hide_index=True, use_container_width=True)

                    st.markdown("### Performance by competition and market")
                    competition_performance = metrics_frame.groupby(
                        ["Competition", "Market"], dropna=False, as_index=False
                    ).agg(
                        Forecasts=("Prediction ID", "nunique"),
                        Accuracy=("Correct", "mean"),
                        Brier=("Brier", "mean"),
                        Log_loss=("Log loss", "mean"),
                    )
                    competition_performance["Sample status"] = np.where(
                        competition_performance["Forecasts"] < 20,
                        "Small sample · exploratory",
                        "Descriptive sample",
                    )
                    selected_perf_market = st.selectbox(
                        "Compare competitions for market",
                        sorted(competition_performance["Market"].dropna().unique().tolist()),
                        key="tracking_competition_market",
                    )
                    comp_performance_view = competition_performance[
                        competition_performance["Market"] == selected_perf_market
                    ].sort_values("Brier", ascending=True)
                    st.dataframe(comp_performance_view.style.format({
                        "Accuracy": "{:.1%}", "Brier": "{:.4f}", "Log_loss": "{:.4f}"
                    }), hide_index=True, use_container_width=True)
                    if len(comp_performance_view) > 1:
                        comp_chart = px.bar(
                            comp_performance_view.sort_values("Brier", ascending=True),
                            x="Competition", y="Brier", color="Sample status",
                            title=f"{selected_perf_market}: Brier score by competition",
                            hover_data=["Forecasts", "Accuracy", "Log_loss"],
                        )
                        comp_chart.update_layout(
                            template="plotly_white", height=360,
                            margin=dict(l=10, r=10, t=48, b=10),
                            yaxis_title="Mean Brier score",
                        )
                        st.plotly_chart(comp_chart, use_container_width=True)
                    st.caption(
                        "Lower Brier and log-loss values indicate better probabilistic scores. "
                        "Competition comparisons are descriptive, not league rankings: provider coverage, "
                        "forecast volume and sample composition can differ. Groups with fewer than 20 "
                        "settled forecasts are explicitly marked as small-sample exploratory results."
                    )
                st.markdown("### Settled forecast audit")
                display_cols = [col for col in [
                    "generated_at_utc", "competition", "home_team", "away_team",
                    "p_home", "p_draw", "p_away", "actual_1x2",
                    "actual_home_goals", "actual_away_goals", "model_version"
                ] if col in settled.columns]
                st.dataframe(settled[display_cols].sort_values("generated_at_utc", ascending=False),
                             hide_index=True, use_container_width=True)
            else:
                st.info("Saved forecasts are waiting for completed fixture results. Reconcile again after results have been synchronised.")
            st.download_button("Download complete prediction ledger (CSV)", ledger.to_csv(index=False),
                               file_name="kfi_prediction_ledger.csv", mime="text/csv", use_container_width=True)
            st.caption("Prototype storage uses a local CSV file. Streamlit Community Cloud storage is ephemeral; a production release must use PostgreSQL or Supabase for durable, multi-user forecast tracking.")

elif page == "Executive overview":
    st.markdown(
        '<div class="kfi-overview-intro"><div><div class="kfi-eyebrow">YOUR FOOTBALL INTELLIGENCE WORKSPACE</div>'
        '<div class="kfi-overview-heading">The global game, interpreted through data.</div>'
        '<div class="kfi-overview-description">Explore fixtures, understand team performance and evaluate probability forecasts — all in one research-led workspace.</div></div>'
        '<div class="kfi-overview-status"><span class="kfi-status-dot"></span> PLATFORM ONLINE</div></div>',
        unsafe_allow_html=True,
    )

    st.markdown("### Platform at a glance")
    k1,k2,k3,k4 = st.columns(4)
    with k1: metric_card("Fixtures indexed", f"{len(fixtures):,}", "Records in the current data store")
    with k2: metric_card("Completed matches", f"{len(completed):,}", "Scored results available for analysis")
    with k3: metric_card("Competitions", f"{leagues:,}", f"Across {countries:,} represented countries")
    with k4: metric_card("Upcoming fixtures", f"{len(upcoming):,}", "Fixtures currently in the catalogue")

    st.markdown("### Workspaces")
    nav_left, nav_right = st.columns(2)
    with nav_left:
        if st.button("Open Daily predictions →", key="overview_open_daily_compact", use_container_width=True):
            st.session_state["kfi_pending_workspace"] = "Daily predictions"
            st.rerun()
    with nav_right:
        if st.button("Open Match intelligence →", key="overview_open_match_compact", use_container_width=True):
            st.session_state["kfi_pending_workspace"] = "Match intelligence"
            st.rerun()

    overview_upcoming = upcoming[upcoming["date"].notna()].copy()
    if overview_upcoming.empty:
        st.markdown("### Upcoming games")
        st.info("No upcoming fixtures are currently available. Use Data operations in the sidebar to synchronise the fixture catalogue.")
    else:
        overview_upcoming = overview_upcoming.sort_values("date")
        today = date.today()
        upcoming_days = sorted(overview_upcoming["date"].dt.date.unique().tolist())
        default_day = today if today in upcoming_days else next((d for d in upcoming_days if d >= today), upcoming_days[0])
        date_col, count_col = st.columns([1, 2], vertical_alignment="bottom")
        with date_col:
            display_day = st.selectbox(
                "Browse fixture day",
                options=upcoming_days,
                index=upcoming_days.index(default_day),
                format_func=lambda d: ("Today · " if d == today else "Tomorrow · " if d == today + pd.Timedelta(days=1) else "") + d.strftime("%a, %d %b %Y"),
                key="overview_fixture_day",
            )
        day_fixtures = overview_upcoming[overview_upcoming["date"].dt.date == display_day].copy()
        day_label = "Today" if display_day == today else "Tomorrow" if display_day == today + pd.Timedelta(days=1) else display_day.strftime("%A, %d %B %Y")
        with count_col:
            st.caption(f"{len(day_fixtures)} scheduled fixture(s) on {display_day.strftime('%d %B %Y')}. Select another available day to browse its full fixture list.")
        st.markdown(f"### Upcoming games · {day_label}")
        st.caption(f"Showing up to 6 of {len(day_fixtures)} fixtures. Use Daily predictions for the full slate.")
        visible_day_fixtures = day_fixtures.head(6)
        card_cols = st.columns(3)
        for idx, (_, match) in enumerate(visible_day_fixtures.iterrows()):
            with card_cols[idx % 3]:
                kick = format_fixture_kickoff(match)
                home = str(match.get("home_team", "Home"))
                away = str(match.get("away_team", "Away"))
                league = str(match.get("league", "Competition"))
                st.markdown(f'<div class="kfi-fixture-card"><div class="kfi-fixture-meta">{league}</div>', unsafe_allow_html=True)
                home_logo_col, teams_col, away_logo_col = st.columns([1, 3, 1], vertical_alignment="center")
                with home_logo_col:
                    render_team_crest(home, match.get("home_logo"), width=42)
                with teams_col:
                    st.markdown(f'<div class="kfi-fixture-teams" style="text-align:center">{home} <span>vs</span> {away}</div><div class="kfi-fixture-time" style="text-align:center">{kick}</div>', unsafe_allow_html=True)
                with away_logo_col:
                    render_team_crest(away, match.get("away_logo"), width=42)
                st.markdown('</div>', unsafe_allow_html=True)
                if st.button(
                    "View match statistics",
                    key=f"overview_match_stats_{match.get('fixture_id')}",
                    use_container_width=True,
                ):
                    st.session_state["kfi_overview_selected_fixture"] = match.get("fixture_id")

        selected_overview_id = st.session_state.get("kfi_overview_selected_fixture")
        selected_overview = day_fixtures[
            day_fixtures["fixture_id"].astype(str) == str(selected_overview_id)
        ] if selected_overview_id is not None else pd.DataFrame()

        if not selected_overview.empty:
            selected_stats_match = selected_overview.iloc[0].to_dict()
            home_name = str(selected_stats_match.get("home_team", ""))
            away_name = str(selected_stats_match.get("away_team", ""))
            st.markdown(f"### Match statistics · {home_name} vs {away_name}")
            st.caption(
                f"{selected_stats_match.get('league', 'Competition')} · "
                f"{format_fixture_kickoff(selected_stats_match)}"
            )
            same_comp = completed[
                completed["league_id"].astype(str) == str(selected_stats_match.get("league_id"))
            ].copy()
            same_comp = same_comp[
                prior_fixture_mask(same_comp, selected_stats_match)
            ].sort_values("date", ascending=False)
            home_history = same_comp[
                (same_comp["home_team"].astype(str) == home_name)
                | (same_comp["away_team"].astype(str) == home_name)
            ].head(10)
            away_history = same_comp[
                (same_comp["home_team"].astype(str) == away_name)
                | (same_comp["away_team"].astype(str) == away_name)
            ].head(10)
            h2h = same_comp[
                ((same_comp["home_team"].astype(str) == home_name) & (same_comp["away_team"].astype(str) == away_name))
                | ((same_comp["home_team"].astype(str) == away_name) & (same_comp["away_team"].astype(str) == home_name))
            ].head(10)

            def overview_form_summary(history, team):
                if history.empty:
                    return {"Played": 0, "W": 0, "D": 0, "L": 0, "GF": 0, "GA": 0, "Form": "No data"}
                played = wins = draws = losses = goals_for = goals_against = 0
                form = []
                for _, result in history.iterrows():
                    is_home = str(result.get("home_team")) == team
                    gf = result.get("home_goals") if is_home else result.get("away_goals")
                    ga = result.get("away_goals") if is_home else result.get("home_goals")
                    if pd.isna(gf) or pd.isna(ga):
                        continue
                    gf, ga = int(gf), int(ga)
                    played += 1
                    goals_for += gf
                    goals_against += ga
                    outcome = "W" if gf > ga else "D" if gf == ga else "L"
                    wins += outcome == "W"
                    draws += outcome == "D"
                    losses += outcome == "L"
                    form.append(outcome)
                return {"Played": played, "W": wins, "D": draws, "L": losses,
                        "GF": goals_for, "GA": goals_against, "Form": " ".join(form[:5]) or "No data"}

            home_form = overview_form_summary(home_history, home_name)
            away_form = overview_form_summary(away_history, away_name)
            form_cols = st.columns(2)
            with form_cols[0]:
                st.markdown(f"**{home_name} · Last 10**")
                st.dataframe(pd.DataFrame([home_form]), hide_index=True, use_container_width=True)
            with form_cols[1]:
                st.markdown(f"**{away_name} · Last 10**")
                st.dataframe(pd.DataFrame([away_form]), hide_index=True, use_container_width=True)

            st.markdown("#### Head-to-head")
            if h2h.empty:
                st.info("No previous head-to-head results are available in the stored competition history.")
            else:
                h2h_view = h2h[["date", "home_team", "home_goals", "away_goals", "away_team"]].copy()
                st.dataframe(h2h_view, hide_index=True, use_container_width=True)
            st.markdown("#### KFI model estimates")
            st.caption(
                "These are pre-match model estimates derived from stored results. "
                "They are not live or observed match statistics."
            )
            try:
                prior_stat_rows = stat_history[
                    stat_history["fixture_id"].isin(same_comp["fixture_id"])
                ].copy() if not stat_history.empty and "fixture_id" in stat_history.columns else pd.DataFrame()
                match_estimate = predict_match(selected_stats_match, same_comp, prior_stat_rows)
                estimate_cols = st.columns(4)
                estimate_cols[0].metric(
                    "Home win",
                    f"{match_estimate['home_win']:.1%}",
                )
                estimate_cols[1].metric("Draw", f"{match_estimate['draw']:.1%}")
                estimate_cols[2].metric("Away win", f"{match_estimate['away_win']:.1%}")
                estimate_cols[3].metric(
                    "Expected goals",
                    f"{match_estimate['home_xg_model']:.2f} – {match_estimate['away_xg_model']:.2f}",
                )
                market_rows = [
                    {"Market": "Over 1.5 goals", "Estimated probability": match_estimate["over_1_5"]},
                    {"Market": "Over 2.5 goals", "Estimated probability": match_estimate["over_2_5"]},
                    {"Market": "Under 2.5 goals", "Estimated probability": match_estimate["under_2_5"]},
                    {"Market": "Over 3.5 goals", "Estimated probability": match_estimate["over_3_5"]},
                    {"Market": "Both teams to score", "Estimated probability": match_estimate["btts_yes"]},
                    {"Market": "Both teams NOT to score", "Estimated probability": match_estimate["btts_no"]},
                    {"Market": "Home or draw", "Estimated probability": match_estimate["home_or_draw"]},
                    {"Market": "Away or draw", "Estimated probability": match_estimate["away_or_draw"]},
                    {"Market": "Home or away", "Estimated probability": match_estimate["home_or_away"]},
                ]
                st.dataframe(
                    pd.DataFrame(market_rows).assign(
                        **{"Estimated probability": lambda frame: frame["Estimated probability"].map(lambda value: f"{value:.1%}")}
                    ),
                    hide_index=True,
                    use_container_width=True,
                )
                score_col, evidence_col = st.columns([1, 2])
                with score_col:
                    st.metric("Most likely score", match_estimate["top_score"])
                with evidence_col:
                    st.caption(
                        f"Model evidence: {match_estimate['history_n']} prior competition matches. "
                        f"{match_estimate['model_status']}."
                    )
                optional_count_markets = []
                if match_estimate.get("expected_corners") is not None:
                    optional_count_markets.append({
                        "Metric": "Expected total corners",
                        "Estimate": f"{match_estimate['expected_corners']:.1f}",
                    })
                if match_estimate.get("expected_yellow_cards") is not None:
                    optional_count_markets.append({
                        "Metric": "Expected yellow cards",
                        "Estimate": f"{match_estimate['expected_yellow_cards']:.1f}",
                    })
                if match_estimate.get("expected_red_cards") is not None:
                    optional_count_markets.append({
                        "Metric": "Expected red cards",
                        "Estimate": f"{match_estimate['expected_red_cards']:.2f}",
                    })
                if optional_count_markets:
                    st.markdown("##### Additional count-market estimates")
                    st.dataframe(pd.DataFrame(optional_count_markets), hide_index=True, use_container_width=True)
                else:
                    st.info(
                        "Corner and card estimates are not available because the stored history "
                        "does not yet contain enough match-level event statistics."
                    )
            except Exception as exc:
                st.warning(f"Model estimates are unavailable for this fixture: {type(exc).__name__}: {exc}")

            if min(home_form["Played"], away_form["Played"]) < 3:
                st.warning("Limited historical sample for one or both teams. Treat comparisons as exploratory.")
            if st.button("Close match statistics", key="overview_close_match_stats"):
                st.session_state.pop("kfi_overview_selected_fixture", None)
                st.rerun()

        with st.expander("Generate and inspect predictions", expanded=False):
            st.markdown("#### Possible match predictions")
            st.caption("Generate probability-based estimates for every fixture on the selected day. These are model estimates, not guaranteed outcomes.")
            if st.button("Generate predictions for this day", type="primary", key="overview_generate_day_predictions", use_container_width=True):
                overview_predictions = []
                overview_errors = []
                stats_context_overview = pd.DataFrame()
                if not stat_history.empty and "fixture_id" in stat_history.columns:
                    stats_context_overview = stat_history.merge(
                        fixtures[["fixture_id", "date", "league_id", "kickoff_precision"]].drop_duplicates("fixture_id"),
                        on="fixture_id", how="left"
                    )
                with st.spinner("Estimating match probabilities for the selected day…"):
                    for _, fixture_row in day_fixtures.sort_values("date").iterrows():
                        fixture = fixture_row.to_dict()
                        prior = completed[
                            (completed["league_id"] == fixture.get("league_id"))
                            & prior_fixture_mask(completed, fixture)
                            & (completed["fixture_id"] != fixture["fixture_id"])
                        ].copy()
                        if stats_context_overview.empty:
                            fixture_stats = stat_history
                        else:
                            fixture_stats = stats_context_overview[
                                prior_fixture_mask(stats_context_overview, fixture)
                                & (stats_context_overview["league_id"] == fixture.get("league_id"))
                            ].drop(columns=["date", "league_id"], errors="ignore")
                        try:
                            estimate = predict_match(fixture, prior, fixture_stats)
                            probabilities = {
                                "Home": estimate["home_win"],
                                "Draw": estimate["draw"],
                                "Away": estimate["away_win"],
                            }
                            top_outcome = max(probabilities, key=probabilities.get)
                            overview_predictions.append({
                                "Kick-off": format_fixture_kickoff(fixture),
                                "Competition": fixture.get("league", ""),
                                "Fixture": f'{fixture.get("home_team", "Home")} vs {fixture.get("away_team", "Away")}',
                                "Most likely 1X2": top_outcome,
                                "Home win": estimate["home_win"],
                                "Draw": estimate["draw"],
                                "Away win": estimate["away_win"],
                                "Over 2.5": estimate["over_2_5"],
                                "BTTS Yes": estimate["btts_yes"],
                                "Expected goals": f'{estimate["home_xg_model"]:.2f} – {estimate["away_xg_model"]:.2f}',
                                "Prior matches": estimate["history_n"],
                                "Evidence": "League baseline only" if len(prior) == 0 else ("Limited sample" if len(prior) < 10 else "Historical data"),
                            })
                        except Exception as exc:
                            overview_errors.append({
                                "Fixture": f'{fixture.get("home_team", "Home")} vs {fixture.get("away_team", "Away")}',
                                "Error": f"{type(exc).__name__}: {exc}",
                            })
                st.session_state["kfi_overview_day_predictions"] = {
                    "day": display_day.isoformat(),
                    "rows": overview_predictions,
                    "errors": overview_errors,
                }

            saved_day_predictions = st.session_state.get("kfi_overview_day_predictions", {})
            if saved_day_predictions.get("day") == display_day.isoformat():
                prediction_rows = saved_day_predictions.get("rows", [])
                if prediction_rows:
                    prediction_frame = pd.DataFrame(prediction_rows)
                    probability_columns = ["Home win", "Draw", "Away win", "Over 2.5", "BTTS Yes"]
                    for probability_column in probability_columns:
                        prediction_frame[probability_column] = prediction_frame[probability_column].map(
                            lambda value: f"{float(value):.1%}" if pd.notna(value) else "—"
                        )
                    st.dataframe(prediction_frame, use_container_width=True, hide_index=True)
                    st.download_button(
                        "Download selected-day predictions",
                        pd.DataFrame(prediction_rows).to_csv(index=False),
                        file_name=f"kfi_predictions_{display_day.isoformat()}.csv",
                        mime="text/csv",
                        key="overview_download_day_predictions",
                    )
                    if any(row.get("Evidence") != "Historical data" for row in prediction_rows):
                        st.warning("Some forecasts rely on limited history or a generic competition baseline. Treat these estimates as exploratory rather than team-specific.")
                if saved_day_predictions.get("errors"):
                    st.warning(f'{len(saved_day_predictions["errors"])} fixture(s) could not be modelled.')
                    st.dataframe(pd.DataFrame(saved_day_predictions["errors"]), use_container_width=True, hide_index=True)
                if not prediction_rows and not saved_day_predictions.get("errors"):
                    st.info("No predictions were generated for this date.")


    with st.expander("Competition landscape and recent results", expanded=False):
        lower_left, lower_right = st.columns([1.15, 1])
        with lower_left:
            st.markdown("### Competition landscape")
            if not fixtures.empty and "league" in fixtures:
                comp = fixtures.groupby(["league","country"], dropna=False).size().reset_index(name="fixtures").sort_values("fixtures", ascending=False).head(12)
                fig = px.bar(comp, x="fixtures", y="league", color="country", orientation="h", title="Fixture records by competition")
                fig.update_layout(template="plotly_white", height=390, margin=dict(l=8,r=8,t=48,b=8), legend_title="Country", yaxis_title=None, xaxis_title="Fixtures")
                st.plotly_chart(fig, use_container_width=True)
            else:
                st.caption("Competition metadata will appear after fixture ingestion.")
        with lower_right:
            st.markdown("### Recent results")
            recent = completed.sort_values("date", ascending=False).head(8)
            if recent.empty:
                st.caption("No completed matches have been collected yet.")
            else:
                for _, match in recent.iterrows():
                    st.markdown(f'<div class="kfi-result-row"><div class="kfi-result-meta">{match.get("league", "Competition")} · {match["date"].strftime("%d %b %Y") if pd.notna(match.get("date")) else "Date unavailable"}</div>', unsafe_allow_html=True)
                    rhome, score, raway = st.columns([2, 1, 2], vertical_alignment="center")
                    with rhome:
                        render_team_crest(match.get("home_team", "Home"), match.get("home_logo"), width=30)
                        st.caption(str(match.get("home_team", "Home")))
                    with score:
                        st.markdown(f'<div style="text-align:center;font-weight:800;color:#0B3045">{int(match["home_goals"])} – {int(match["away_goals"])}</div>', unsafe_allow_html=True)
                    with raway:
                        render_team_crest(match.get("away_team", "Away"), match.get("away_logo"), width=30)
                        st.caption(str(match.get("away_team", "Away")))
                    st.markdown('</div>', unsafe_allow_html=True)




elif page == "Match intelligence":
    st.markdown('<div class="kfi-eyebrow">MATCH INTELLIGENCE / CONTEXTUAL ANALYSIS</div>', unsafe_allow_html=True)
    st.subheader("Match intelligence centre")
    st.markdown('<div class="kfi-section-intro">Investigate a fixture using pre-match team form, competition-specific history and head-to-head context. Historical information is restricted to records available before kick-off.</div>', unsafe_allow_html=True)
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
        & prior_fixture_mask(completed, match)
        & (completed["fixture_id"] != chosen_id)
    ].copy()
    if len(hist) < 10:
        st.warning(f"Limited competition-specific history ({len(hist)} completed matches). Treat the forecast as exploratory.")
    # Join statistic rows to fixture metadata and enforce the same pre-kickoff,
    # same-competition information set used by the goal model.
    if not stat_history.empty and "fixture_id" in stat_history.columns:
        stat_context = stat_history.merge(
            fixtures[["fixture_id", "date", "league_id", "kickoff_precision"]].drop_duplicates("fixture_id"),
            on="fixture_id", how="left"
        )
        stat_context = stat_context[
            prior_fixture_mask(stat_context, match)
            & (stat_context["league_id"] == match.get("league_id"))
        ].drop(columns=["date", "league_id"], errors="ignore")
    else:
        stat_context = stat_history
    try:
        pred = predict_match(match, hist, stat_context)
    except Exception as exc:
        st.error(f"Could not estimate this fixture: {exc}")
        st.stop()
    st.markdown('<div class="kfi-eyebrow">MATCH CENTRE  /  FIXTURE ANALYSIS</div>', unsafe_allow_html=True)
    head_home, head_mid, head_away = st.columns([2, 1, 2], vertical_alignment="center")
    with head_home:
        render_remote_logo(match.get("home_logo"), width=76)
        st.markdown(f"### {match['home_team']}")
        st.caption("HOME")
    with head_mid:
        st.markdown("<div style='text-align:center;font-size:1.1rem;font-weight:800;color:#64748B'>VS</div>", unsafe_allow_html=True)
        st.caption(str(match.get("date", "")))
    with head_away:
        render_remote_logo(match.get("away_logo"), width=76)
        st.markdown(f"### {match['away_team']}")
        st.caption("AWAY")
    meta_bits = [str(match.get("league", "")), str(match.get("country", ""))]
    if match.get("venue"):
        meta_bits.append(str(match["venue"]))
    render_remote_logo(match.get("league_logo"), width=42)
    st.caption("  ·  ".join(bit for bit in meta_bits if bit))
    st.divider()

    # Team form uses only completed matches before the selected fixture kick-off.
    prior_all = completed[prior_fixture_mask(completed, match)].copy()
    def recent_form(team_id, limit=5):
        team_rows = prior_all[
            (prior_all["home_id"] == team_id) | (prior_all["away_id"] == team_id)
        ].sort_values("date", ascending=False).head(limit).copy()
        form = []
        for _, row in team_rows.iterrows():
            is_home = row["home_id"] == team_id
            scored = row["home_goals"] if is_home else row["away_goals"]
            conceded = row["away_goals"] if is_home else row["home_goals"]
            opponent = row["away_team"] if is_home else row["home_team"]
            result = "W" if scored > conceded else ("D" if scored == conceded else "L")
            form.append({"Date": row["date"].strftime("%d %b %Y"), "Opponent": opponent,
                         "Score": f"{int(scored)}–{int(conceded)}", "Result": result})
        return team_rows, form

    home_rows, home_form = recent_form(match.get("home_id"))
    away_rows, away_form = recent_form(match.get("away_id"))

    def form_summary(team_rows, team_id):
        if team_rows.empty:
            return None
        played = len(team_rows)
        wins = draws = goals_for = goals_against = clean_sheets = 0
        for _, result_row in team_rows.iterrows():
            is_home = result_row["home_id"] == team_id
            scored = int(result_row["home_goals"] if is_home else result_row["away_goals"])
            conceded = int(result_row["away_goals"] if is_home else result_row["home_goals"])
            goals_for += scored
            goals_against += conceded
            wins += int(scored > conceded)
            draws += int(scored == conceded)
            clean_sheets += int(conceded == 0)
        points = wins * 3 + draws
        return {
            "Played": played, "W-D-L": f"{wins}-{draws}-{played-wins-draws}",
            "Points per game": points / played, "Goals for / match": goals_for / played,
            "Goals against / match": goals_against / played, "Clean sheets": clean_sheets,
        }

    st.markdown("### Recent team form · last five completed matches")
    form_left, form_right = st.columns(2)
    for panel, team_name, team_rows, team_form, team_id in [
        (form_left, match["home_team"], home_rows, home_form, match.get("home_id")),
        (form_right, match["away_team"], away_rows, away_form, match.get("away_id")),
    ]:
        with panel:
            st.markdown(f"**{team_name}**")
            summary = form_summary(team_rows, team_id)
            if team_form and summary:
                m1, m2, m3 = st.columns(3)
                m1.metric("Record", summary["W-D-L"])
                m2.metric("Points / game", f'{summary["Points per game"]:.2f}')
                m3.metric("Goals for / game", f'{summary["Goals for / match"]:.2f}')
                m4, m5, m6 = st.columns(3)
                m4.metric("Goals against / game", f'{summary["Goals against / match"]:.2f}')
                m5.metric("Clean sheets", str(summary["Clean sheets"]))
                m6.metric("Matches", str(summary["Played"]))
                st.dataframe(pd.DataFrame(team_form), hide_index=True, use_container_width=True)
            else:
                st.caption("No earlier completed matches available.")

    h2h = hist[
        ((hist["home_id"] == match.get("home_id")) & (hist["away_id"] == match.get("away_id")))
        | ((hist["home_id"] == match.get("away_id")) & (hist["away_id"] == match.get("home_id")))
    ].sort_values("date", ascending=False).head(5)
    with st.expander("Head-to-head history · same competition", expanded=False):
        if h2h.empty:
            st.caption("No prior head-to-head fixtures found in the selected competition.")
        else:
            h2h_display = h2h[["date", "home_team", "home_goals", "away_goals", "away_team"]].copy()
            h2h_display["date"] = h2h_display["date"].dt.strftime("%d %b %Y")
            st.dataframe(h2h_display, hide_index=True, use_container_width=True)

    a,b,c = st.columns(3)
    a.metric("Home win", f"{pred['home_win']:.1%}")
    b.metric("Draw", f"{pred['draw']:.1%}")
    c.metric("Away win", f"{pred['away_win']:.1%}")
    st.markdown("### Outcome probability profile")
    outcome = pd.DataFrame({"Outcome":["Home win","Draw","Away win"],"Probability":[pred["home_win"],pred["draw"],pred["away_win"]]})
    fig = px.bar(outcome,x="Outcome",y="Probability",text=outcome["Probability"].map(lambda x:f"{x:.1%}"), range_y=[0,1])
    fig.update_traces(textposition="outside")
    fig.update_layout(template="plotly_white",height=300,showlegend=False,margin=dict(l=10,r=10,t=15,b=10),yaxis_tickformat=".0%")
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
    score_fig.update_layout(template="plotly_white", height=430, margin=dict(l=10,r=10,t=20,b=10))
    st.plotly_chart(score_fig, use_container_width=True)
    st.info(f"Model specification: {pred['model_status']}. Training sample: {pred['history_n']} prior same-competition matches. This is an uncalibrated research baseline, not a certainty.")
    st.download_button("Download match analysis (CSV)",pd.DataFrame([pred]).to_csv(index=False),file_name=f"kfi_match_{chosen_id}.csv",mime="text/csv")

elif page == "Competition & team intelligence":
    st.markdown('<div class="kfi-eyebrow">COMPETITION INTELLIGENCE / TEAM PERFORMANCE</div>', unsafe_allow_html=True)
    st.subheader("Competition and team intelligence")
    st.markdown('<div class="kfi-section-intro">Explore league standings, scoring profiles, home-away performance and estimated team strength using completed, scored matches. Rankings are descriptive rather than forecasts.</div>', unsafe_allow_html=True)
    if completed.empty:
        st.info("No completed scored matches are available for competition analysis.")
        st.stop()

    st.markdown("### Team identity and provider reconciliation")
    st.write("KFI normalizes case, accents and punctuation automatically. Cross-provider club names are merged only when you provide an explicit alias mapping; uncertain or fuzzy matches are never merged automatically.")
    with st.expander("Manage team-name aliases", expanded=False):
        st.caption("Upload a CSV with exactly these columns: source_name, canonical_name. Example: 'Man United' → 'Manchester United'. Apply only mappings you have verified.")
        alias_template = pd.DataFrame([
            {"source_name": "Man United", "canonical_name": "Manchester United"},
            {"source_name": "Manchester Utd", "canonical_name": "Manchester United"},
        ])
        st.download_button("Download alias CSV template", alias_template.to_csv(index=False), file_name="kfi_team_alias_template.csv", mime="text/csv")
        alias_file = st.file_uploader("Upload verified team aliases (CSV)", type=["csv"], key="team_identity_alias_upload")
        alias_frame = None
        if alias_file is not None:
            try:
                alias_frame = pd.read_csv(alias_file)
                st.success(f"Loaded {len(alias_frame):,} alias rows for this session.")
            except Exception as exc:
                st.error(f"Could not read alias file: {exc}")
                alias_frame = None

    competition_frame = completed.copy()
    if alias_frame is not None:
        try:
            competition_frame = apply_team_aliases(competition_frame, alias_frame)
        except Exception as exc:
            st.error(f"Alias mapping rejected: {exc}")
            st.stop()
    identity_registry = build_team_registry(competition_frame)
    name_collisions = find_name_collisions(identity_registry)
    id1, id2, id3 = st.columns(3)
    id1.metric("Observed team labels", f"{identity_registry['Team'].nunique():,}" if not identity_registry.empty else "0")
    id2.metric("Competition-team entities", f"{len(identity_registry):,}")
    id3.metric("Name collisions for review", f"{len(name_collisions):,}")
    with st.expander("View team identity registry", expanded=False):
        st.dataframe(identity_registry, use_container_width=True, hide_index=True)
        st.download_button("Export team identity registry", identity_registry.to_csv(index=False), file_name="kfi_team_identity_registry.csv", mime="text/csv")
        if not name_collisions.empty:
            st.warning("These labels share the same normalized key. Review them; KFI does not merge them automatically.")
            st.dataframe(name_collisions, use_container_width=True, hide_index=True)
        else:
            st.caption("No exact normalized-name collisions were detected in this selected data population.")
    if "league" not in competition_frame:
        st.warning("Competition names are not available in the stored fixture data.")
        st.stop()
    competition_frame["league"] = competition_frame["league"].fillna("Competition not specified")
    if "country" not in competition_frame:
        competition_frame["country"] = None
    competition_frame["country"] = competition_frame["country"].fillna("Country not specified")
    competition_frame["competition_label"] = competition_frame["country"].astype(str) + " · " + competition_frame["league"].astype(str)
    competition_labels = sorted(competition_frame["competition_label"].unique().tolist())
    chosen_competition = st.selectbox("Competition", competition_labels, key="team_intel_competition")
    competition_subset = competition_frame[competition_frame["competition_label"] == chosen_competition].copy()
    if "season" in competition_subset and competition_subset["season"].notna().any():
        season_options = sorted(competition_subset["season"].dropna().astype(str).unique().tolist(), reverse=True)
        chosen_season = st.selectbox("Season", season_options, key="team_intel_season")
        comp = competition_subset[competition_subset["season"].astype(str) == chosen_season].copy()
    else:
        st.warning("Season metadata is unavailable. The analysis below combines all stored seasons and must not be interpreted as a single-season league table.")
        comp = competition_subset
    comp = comp.sort_values("date", kind="stable")
    standings = build_competition_table(comp)

    if standings.empty:
        st.info("This competition has no completed, scored matches.")
        st.stop()

    latest_date = comp["date"].max()
    st.caption(f"{chosen_competition} · {len(comp):,} completed matches · latest result {latest_date.strftime('%d %b %Y') if pd.notna(latest_date) else 'unknown'}")
    tab_standings, tab_team, tab_venue, tab_performance, tab_strength = st.tabs(["Competition table", "Team profile", "Home / away analysis", "Advanced performance", "Predictive team strength"])

    with tab_standings:
        st.markdown("### Results-based competition table")
        st.dataframe(standings, use_container_width=True, hide_index=True)
        st.caption("Points: 3 for a win, 1 for a draw, 0 for a loss. This is a table reconstructed from the imported completed results, not an official league table; incomplete competition coverage can change rankings.")
        st.download_button("Download competition table", standings.to_csv(index=False), file_name="kfi_competition_table.csv", mime="text/csv")

    team_options = sorted(set(comp["home_team"].dropna().astype(str)) | set(comp["away_team"].dropna().astype(str)))
    with tab_team:
        selected_team = st.selectbox("Team", team_options, key="team_intel_profile_team")
        team_identity_rows = comp[(comp["home_team"].astype(str) == selected_team) | (comp["away_team"].astype(str) == selected_team)].sort_values("date", ascending=False)
        if not team_identity_rows.empty:
            identity_match = team_identity_rows.iloc[0]
            team_logo_col, team_name_col = st.columns([1, 5], vertical_alignment="center")
            with team_logo_col:
                team_logo = identity_match.get("home_logo") if str(identity_match.get("home_team")) == selected_team else identity_match.get("away_logo")
                render_team_crest(selected_team, team_logo, width=76)
            with team_name_col:
                st.markdown(f"### {selected_team}")
                st.caption(f"Latest available crest metadata · {chosen_competition}")
        team_history = build_team_match_history(comp, selected_team)
        if team_history.empty:
            st.info("No completed match history is available for this team.")
        else:
            form = team_form_summary(team_history)
            recent = team_history.head(5)
            form_string = "  ·  ".join(recent["Result"].tolist())
            # Build competition-local Elo IDs from normalized team names so
            # provider-specific numeric IDs are not mixed or compared directly.
            elo_matches = comp.copy()
            all_names = pd.concat([elo_matches["home_team"], elo_matches["away_team"]]).astype(str)
            name_keys = all_names.str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip()
            id_map = {name: idx + 1 for idx, name in enumerate(sorted(name_keys.unique()))}
            elo_matches["home_id"] = elo_matches["home_team"].astype(str).str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().map(id_map)
            elo_matches["away_id"] = elo_matches["away_team"].astype(str).str.lower().str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().map(id_map)
            ratings = calculate_elo_ratings(elo_matches)
            selected_key = selected_team.lower()
            selected_norm = pd.Series([selected_key]).str.replace(r"[^a-z0-9]+", " ", regex=True).str.strip().iloc[0]
            selected_elo = ratings.get(id_map.get(selected_norm), 1500.0)
            last5 = team_history.head(5)
            wins = int(last5["Result"].eq("W").sum())
            draws = int(last5["Result"].eq("D").sum())
            losses = int(last5["Result"].eq("L").sum())
            k1, k2, k3, k4, k5 = st.columns(5)
            k1.metric("Matches analysed", f"{len(team_history):,}")
            k2.metric("Last 5 form", f"{wins}W · {draws}D · {losses}L")
            k3.metric("Goals scored", f"{int(team_history['GF'].sum()):,}")
            k4.metric("Goals conceded", f"{int(team_history['GA'].sum()):,}")
            k5.metric("Elo rating", f"{selected_elo:.0f}")
            st.markdown("### Recent form windows")
            st.dataframe(form, use_container_width=True, hide_index=True)
            st.caption(f"Most recent results: {form_string or 'Not enough matches'}. Elo starts at 1500 and uses the platform's provisional K-factor and home advantage; it is a descriptive rating, not a calibrated probability.")
            st.markdown("### Recent match history")
            history_view = team_history[["date", "Venue", "Opponent", "GF", "GA", "Result", "Points", "Clean sheet", "BTTS", "Over 2.5"]].copy()
            st.dataframe(history_view.head(30), use_container_width=True, hide_index=True)
            st.download_button("Download team match history", history_view.to_csv(index=False), file_name="kfi_team_match_history.csv", mime="text/csv")

    with tab_venue:
        venue_rows = []
        for venue_name, team_col, gf_col, ga_col in [
            ("Home", "home_team", "home_goals", "away_goals"),
            ("Away", "away_team", "away_goals", "home_goals"),
        ]:
            side = comp.groupby(team_col).agg(
                Matches=("fixture_id", "nunique") if "fixture_id" in comp else (team_col, "size"),
                Goals_for=(gf_col, "sum"), Goals_against=(ga_col, "sum"),
            ).reset_index().rename(columns={team_col: "Team"})
            side["Venue"] = venue_name
            side["Goal difference"] = side["Goals_for"] - side["Goals_against"]
            venue_rows.append(side)
        venue_table = pd.concat(venue_rows, ignore_index=True)
        st.markdown("### Home and away scoring profiles")
        st.dataframe(venue_table.sort_values(["Venue", "Goal difference"], ascending=[True, False]), use_container_width=True, hide_index=True)
        st.caption("Home and away figures are computed separately from completed scored fixtures in the selected competition.")

        st.download_button("Download home / away profiles", venue_table.to_csv(index=False), file_name="kfi_home_away_profiles.csv", mime="text/csv")

    with tab_performance:
        st.markdown("### Advanced team performance analytics")
        st.caption("All metrics are calculated from completed scorelines in the selected competition and season. They do not use xG, shots, possession or player-level data.")
        min_sample = st.slider("Minimum matches required for performance ranking", min_value=3, max_value=20, value=5, key="team_perf_min_sample")
        performance = team_performance_table(comp, min_matches=min_sample)
        eligible = performance[performance["Sample status"] == "Eligible"].copy()
        eligible_count = len(eligible)
        p1, p2, p3 = st.columns(3)
        p1.metric("Teams analysed", f"{len(performance):,}")
        p2.metric("Eligible for ranking", f"{eligible_count:,}")
        p3.metric("Minimum sample", f"{min_sample} matches")
        if eligible.empty:
            st.warning("No team has reached the selected minimum sample. Reduce the threshold or import more completed results.")
        else:
            st.markdown("#### Competition-adjusted performance table")
            display_cols = [
                "Performance rank", "Team", "Matches", "Points per match", "Win rate",
                "GF per match", "GA per match", "Attack index", "Defence index",
                "Goal difference per match", "Goal-difference SD",
                "Clean-sheet rate", "BTTS rate", "Over 2.5 rate",
            ]
            st.dataframe(
                eligible[display_cols].style.format({
                    "Points per match": "{:.2f}", "Win rate": "{:.1%}",
                    "GF per match": "{:.2f}", "GA per match": "{:.2f}",
                    "Attack index": "{:.1f}", "Defence index": "{:.1f}",
                    "Goal difference per match": "{:.2f}", "Goal-difference SD": "{:.2f}",
                    "Clean-sheet rate": "{:.1%}", "BTTS rate": "{:.1%}", "Over 2.5 rate": "{:.1%}",
                }),
                use_container_width=True, hide_index=True
            )
            st.download_button("Download advanced team performance", performance.to_csv(index=False), file_name="kfi_advanced_team_performance.csv", mime="text/csv")

            chart_col1, chart_col2 = st.columns(2)
            with chart_col1:
                attack_fig = px.bar(
                    eligible.sort_values("Attack index", ascending=False),
                    x="Attack index", y="Team", orientation="h",
                    title="Attacking index (competition average = 100)",
                    hover_data=["Matches", "GF per match"],
                )
                attack_fig.update_layout(template="plotly_white", height=430, yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(attack_fig, use_container_width=True)
            with chart_col2:
                defence_fig = px.bar(
                    eligible.sort_values("Defence index", ascending=False),
                    x="Defence index", y="Team", orientation="h",
                    title="Defensive index (higher = fewer goals conceded)",
                    hover_data=["Matches", "GA per match"],
                )
                defence_fig.update_layout(template="plotly_white", height=430, yaxis={"categoryorder": "total ascending"})
                st.plotly_chart(defence_fig, use_container_width=True)

        st.markdown("#### Team comparison")
        comparison_teams = st.multiselect(
            "Select up to four teams",
            options=sorted(performance["Team"].tolist()),
            default=sorted(performance["Team"].tolist())[:min(2, len(performance))],
            max_selections=4,
            key="team_perf_comparison",
        )
        if comparison_teams:
            comparison = compare_team_performance(comp, comparison_teams)
            compare_cols = [
                "Team", "Matches", "Points per match", "Win rate", "Win rate 95% low",
                "Win rate 95% high", "GF per match", "GA per match", "Attack index",
                "Defence index", "Goal-difference SD", "Sample status",
            ]
            st.dataframe(
                comparison[compare_cols].style.format({
                    "Points per match": "{:.2f}", "Win rate": "{:.1%}",
                    "Win rate 95% low": "{:.1%}", "Win rate 95% high": "{:.1%}",
                    "GF per match": "{:.2f}", "GA per match": "{:.2f}",
                    "Attack index": "{:.1f}", "Defence index": "{:.1f}",
                    "Goal-difference SD": "{:.2f}",
                }),
                use_container_width=True, hide_index=True
            )
            if len(comparison) > 1:
                comparison_fig = px.scatter(
                    comparison, x="Attack index", y="Defence index",
                    size="Matches", color="Team", hover_data=["Points per match", "Win rate"],
                    title="Attack versus defence profile",
                )
                comparison_fig.update_layout(template="plotly_white", height=420)
                st.plotly_chart(comparison_fig, use_container_width=True)

        st.markdown("#### Performance volatility")
        st.caption("Goal-difference SD measures match-to-match variability in team goal difference. It is descriptive and should be interpreted alongside sample size.")
        if not performance.empty:
            volatility = performance[["Team", "Matches", "Goal-difference SD", "Sample status"]].dropna(subset=["Goal-difference SD"])
            volatility = volatility.sort_values("Goal-difference SD", ascending=False)
            st.dataframe(volatility, use_container_width=True, hide_index=True)

        venue_performance = team_venue_performance(comp, min_matches=3)
        st.markdown("#### Home and away performance indicators")
        st.dataframe(venue_performance, use_container_width=True, hide_index=True)
        st.download_button("Download home / away performance indicators", venue_performance.to_csv(index=False), file_name="kfi_team_venue_performance.csv", mime="text/csv")

        st.markdown("#### Metric definitions")
        st.write(
            "- **Attack index:** team goals scored per match divided by the competition-wide team goals-per-match average, multiplied by 100.\n"
            "- **Defence index:** competition-wide goals conceded per team-match divided by the team's goals conceded per match, multiplied by 100. Higher is better; zero conceded is left undefined.\n"
            "- **Win-rate interval:** 95% Wilson score interval for the observed win proportion.\n"
            "- **Goal-difference SD:** sample standard deviation of match-level goal difference; higher means more variable results.\n"
            "- **Minimum sample:** teams below the threshold remain visible but are not ranked."
        )

        st.caption("These are scoreline-derived descriptive indicators, not causal estimates or calibrated forecasts. Competition coverage may be incomplete, and no xG, shots, possession, line-ups or player data are inferred.")

    with tab_strength:
        st.markdown("### Predictive team strength modelling")
        st.caption("Chronological Elo and recency-weighted, league-shrunk goal-rate estimates. Estimates describe the selected competition and season through its latest completed match; they are not calibrated probabilities.")
        s1, s2 = st.columns(2)
        with s1:
            strength_half_life = st.slider("Recency half-life (days)", 60, 1095, 365, 30, key="team_strength_half_life")
        with s2:
            strength_prior = st.slider("League-prior strength (matches)", 1.0, 20.0, 5.0, 1.0, key="team_strength_prior")
        strength_table = build_team_strength_table(
            comp, half_life_days=float(strength_half_life),
            prior_matches=float(strength_prior),
        )
        if strength_table.empty:
            st.info("Insufficient completed results to estimate team strength.")
        else:
            s1, s2, s3, s4 = st.columns(4)
            s1.metric("Teams rated", f"{len(strength_table):,}")
            s2.metric("Established samples", f"{int(strength_table['Sample status'].eq('Established').sum()):,}")
            s3.metric("Recency half-life", f"{strength_half_life} days")
            s4.metric("Prior strength", f"{strength_prior:g} matches")
            st.markdown("#### Team strength ratings")
            strength_cols = [
                "Team", "Matches", "Elo rating", "Attack strength", "Attack 95% low",
                "Attack 95% high", "Defence strength", "Defence 95% low",
                "Defence 95% high", "Strength index", "Effective weighted matches",
                "Sample status",
            ]
            st.dataframe(
                strength_table[strength_cols].style.format({
                    "Elo rating": "{:.0f}", "Attack strength": "{:.1f}",
                    "Attack 95% low": "{:.1f}", "Attack 95% high": "{:.1f}",
                    "Defence strength": "{:.1f}", "Defence 95% low": "{:.1f}",
                    "Defence 95% high": "{:.1f}", "Strength index": "{:.1f}",
                    "Effective weighted matches": "{:.1f}",
                }),
                use_container_width=True, hide_index=True,
            )
            st.download_button(
                "Download team strength ratings", strength_table.to_csv(index=False),
                file_name="kfi_team_strength_ratings.csv", mime="text/csv",
            )
            strength_plot = px.scatter(
                strength_table, x="Attack strength", y="Defence strength",
                size="Matches", color="Sample status", hover_name="Team",
                hover_data=["Elo rating", "Strength index", "Effective weighted matches"],
                title="Attack and defensive strength (competition average = 100)",
            )
            strength_plot.add_hline(y=100, line_dash="dash", line_color="#94A3B8")
            strength_plot.add_vline(x=100, line_dash="dash", line_color="#94A3B8")
            strength_plot.update_layout(template="plotly_white", height=480)
            st.plotly_chart(strength_plot, use_container_width=True)

            chosen_strength_team = st.selectbox(
                "Inspect team strength uncertainty", strength_table["Team"].tolist(),
                key="team_strength_uncertainty_team",
            )
            selected_strength = strength_table[strength_table["Team"] == chosen_strength_team].iloc[0]
            u1, u2 = st.columns(2)
            with u1:
                st.metric(
                    "Attacking index",
                    f"{selected_strength['Attack strength']:.1f}",
                    help="100 is the competition average. Interval is an approximate 95% posterior interval.",
                )
                st.caption(
                    f"Approximate 95% interval: {selected_strength['Attack 95% low']:.1f}–"
                    f"{selected_strength['Attack 95% high']:.1f}"
                )
            with u2:
                st.metric(
                    "Defensive index",
                    f"{selected_strength['Defence strength']:.1f}",
                    help="100 is the competition average; higher means fewer goals conceded.",
                )
                st.caption(
                    f"Approximate 95% interval: {selected_strength['Defence 95% low']:.1f}–"
                    f"{selected_strength['Defence 95% high']:.1f}"
                )
            with st.expander("Methodology and interpretation"):
                st.write(
                    "- **Elo:** ratings start at 1500 and update chronologically from match outcomes, using K=20 and a 60-point home-advantage term.\n"
                    "- **Attack strength:** recency-weighted goals scored per match, shrunk toward the competition scoring baseline.\n"
                    "- **Defence strength:** inverse recency-weighted goals conceded per match, shrunk toward the competition baseline. Higher is better.\n"
                    "- **Shrinkage:** a Gamma-Poisson-style league prior reduces extreme estimates from small samples.\n"
                    "- **Intervals:** normal approximations around the shrunk posterior rates, expressed as indices. These are exploratory uncertainty diagnostics, not calibrated prediction intervals.\n"
                    "- **Strength index:** geometric mean of attack and defence indices. It is a descriptive composite, not a probability."
                )
            st.caption("The model uses completed scorelines only. No xG, shots, possession, line-ups, injuries or odds are inferred. Test predictive value with chronological holdouts before using ratings as a production forecast feature.")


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
        fig.update_layout(template="plotly_white",height=360)
        st.plotly_chart(fig,use_container_width=True)
    with r:
        result_counts = pd.Series(np.select([sample.home_goals>sample.away_goals,sample.home_goals==sample.away_goals],[ "Home win","Draw"],default="Away win")).value_counts().rename_axis("Outcome").reset_index(name="Matches")
        fig = px.pie(result_counts,names="Outcome",values="Matches",hole=.55,title="Observed match outcomes")
        fig.update_layout(template="plotly_white",height=360)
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

    st.markdown("### Goal and BTTS market validation")
    st.caption("Binary market probabilities are evaluated on the same chronological, competition-specific prior-history principle. These results are separate from 1X2 scores.")
    if st.button("Evaluate goals and BTTS markets", key="run_market_backtest"):
        with st.spinner("Evaluating goal and BTTS probabilities…"):
            market_summary, market_forecasts, market_error = walk_forward_market_backtest(
                completed, max_test=max_test
            )
        st.session_state["kfi_market_backtest_summary"] = market_summary
        st.session_state["kfi_market_backtest_forecasts"] = market_forecasts
        st.session_state["kfi_market_backtest_error"] = market_error
    market_summary = st.session_state.get("kfi_market_backtest_summary")
    market_forecasts = st.session_state.get("kfi_market_backtest_forecasts")
    market_error = st.session_state.get("kfi_market_backtest_error")
    if market_error:
        st.warning(market_error)
    elif market_summary is not None and not market_summary.empty:
        st.dataframe(
            market_summary.style.format({
                "brier": "{:.4f}", "log_loss": "{:.4f}",
                "accuracy": "{:.1%}", "mean_probability": "{:.1%}",
                "observed_rate": "{:.1%}",
            }),
            hide_index=True, use_container_width=True
        )
        if market_forecasts is not None and not market_forecasts.empty:
            st.download_button(
                "Download goal and BTTS market backtest",
                market_forecasts.to_csv(index=False),
                file_name="kfi_goal_btts_market_backtest.csv",
                mime="text/csv",
            )

elif page == "Model performance":
    st.markdown('<div class="kfi-eyebrow">RESEARCH & VALIDATION / PROBABILITY QUALITY</div>', unsafe_allow_html=True)
    st.subheader("Model performance and calibration centre")
    st.markdown('<div class="kfi-section-intro">Benchmark model variants on common chronological test fixtures. Examine proper scoring rules, reliability, uncertainty and holdout calibration.</div>', unsafe_allow_html=True)
    st.warning("Calibration diagnostics are meaningful only with sufficient independent historical forecasts. The current calibration is trained on the earlier portion of walk-forward predictions and evaluated on a later holdout; it is not fitted to the same observations used for its reported holdout scores.")

    max_test_perf = st.slider("Maximum historical test fixtures", min_value=30, max_value=500, value=150, step=10, key="perf_max_test")
    min_train_perf = st.slider("Minimum prior matches per competition", min_value=20, max_value=150, value=30, step=10, key="perf_min_train")
    if st.button("Run model comparison", type="primary", use_container_width=True):
        with st.spinner("Running identical chronological backtests for all model variants…"):
            summary, forecasts, error = walk_forward_model_comparison(
                completed, max_test=max_test_perf, minimum_train=min_train_perf
            )
        if error:
            st.warning(error)
        else:
            st.session_state["kfi_model_comparison_summary"] = summary
            st.session_state["kfi_model_comparison_forecasts"] = forecasts
            saved_n = save_performance_records(forecasts)
            st.session_state["kfi_performance_saved_n"] = saved_n
            st.session_state.pop("kfi_calibration_report", None)
            st.session_state.pop("kfi_calibration_holdout", None)

    summary = st.session_state.get("kfi_model_comparison_summary")
    forecasts = st.session_state.get("kfi_model_comparison_forecasts")
    expected_variants = 4
    if summary is not None and not summary.empty and len(summary) != expected_variants:
        st.session_state.pop("kfi_model_comparison_summary", None)
        st.session_state.pop("kfi_model_comparison_forecasts", None)
        summary, forecasts = None, None
        st.info("The saved benchmark predates the four-variant comparison. Run the comparison again to refresh all results.")
    if summary is not None and not summary.empty and forecasts is not None and not forecasts.empty:
        st.markdown("### Side-by-side model benchmark")
        st.caption(f"Common chronological evaluation set · {int(summary['n_test'].min()):,} matched fixtures per model · {pd.to_datetime(forecasts['date']).min():%d %b %Y} to {pd.to_datetime(forecasts['date']).max():%d %b %Y}")
        st.dataframe(summary.style.format({"brier": "{:.4f}", "log_loss": "{:.4f}", "accuracy": "{:.1%}"}), hide_index=True, use_container_width=True)
        metric_choice = st.selectbox("Compare models by metric", ["brier", "log_loss", "accuracy"], key="perf_metric")
        fig = px.bar(summary, x="model", y=metric_choice, color="model", title=f"Model comparison — {metric_choice}", color_discrete_sequence=["#0B3045", "#3478D1", "#16803C", "#72B8DC"])
        fig.update_layout(template="plotly_white", height=390, showlegend=False, xaxis_title="", yaxis_title=metric_choice, font=dict(family="DM Sans, sans-serif", color="#142236"), title_font=dict(family="Manrope, sans-serif", color="#0B3045"), margin=dict(l=18,r=18,t=55,b=90), xaxis_tickangle=-12, paper_bgcolor="#FFFFFF", plot_bgcolor="#FFFFFF")
        st.plotly_chart(fig, use_container_width=True)
        st.caption("Brier score and log loss: lower is better. Accuracy: higher is better. The four variants are tested on the same fixture set; these results are historical diagnostics, not a guarantee of future performance.")

        st.markdown("### Probability reliability")
        model_choice = st.selectbox("Model for reliability analysis", summary["model"].tolist(), key="reliability_model")
        model_forecasts = forecasts[forecasts["model"] == model_choice].copy()
        reliability = reliability_table(model_forecasts, n_bins=10)
        if not reliability.empty:
            outcome_choice = st.selectbox("Outcome class", ["Home", "Draw", "Away"], key="reliability_outcome")
            curve = reliability[reliability["outcome"] == outcome_choice]
            if not curve.empty:
                fig = go.Figure()
                fig.add_trace(go.Scatter(
                    x=curve["mean_predicted"], y=curve["observed_rate"], mode="lines+markers",
                    name="Observed reliability",
                    error_y=dict(type="data", symmetric=False,
                                 array=(curve["ci_high"] - curve["observed_rate"]).clip(lower=0),
                                 arrayminus=(curve["observed_rate"] - curve["ci_low"]).clip(lower=0),
                                 visible=True)
                ))
                fig.add_trace(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(dash="dash"), name="Perfect calibration"))
                fig.update_layout(template="plotly_white", height=380, xaxis_title="Mean predicted probability", yaxis_title="Observed event frequency", xaxis=dict(range=[0, 1], tickformat=".0%"), yaxis=dict(range=[0, 1], tickformat=".0%"))
                st.plotly_chart(fig, use_container_width=True)
                st.dataframe(curve.style.format({"mean_predicted": "{:.1%}", "observed_rate": "{:.1%}", "ci_low": "{:.1%}", "ci_high": "{:.1%}"}), hide_index=True, use_container_width=True)
            st.caption("Each curve is one-vs-rest. Error bars show 95% Wilson confidence intervals for the observed event rate; bins with small n remain highly uncertain. Inspect n before drawing conclusions.")
        st.download_button("Download all model comparison forecasts", forecasts.to_csv(index=False), file_name="kfi_model_comparison_forecasts.csv", mime="text/csv")
        st.caption(f"Saved {st.session_state.get('kfi_performance_saved_n', 0):,} forecast records to the local performance history for this app instance.")

        with st.expander("Previously saved performance history"):
            saved_history = load_performance_records()
            if saved_history.empty:
                st.info("No saved model-performance history is available yet.")
            else:
                st.write(f"{len(saved_history):,} model-fixture forecast records stored locally.")
                st.dataframe(saved_history.tail(100), hide_index=True, use_container_width=True)
                st.download_button("Download saved performance history", saved_history.to_csv(index=False), file_name="kfi_saved_performance_history.csv", mime="text/csv")

        st.markdown("### Probability calibration experiment")
        calibration_method = st.selectbox("Calibration method", ["platt", "isotonic"], format_func=lambda x: "Platt scaling" if x == "platt" else "Isotonic regression", key="calibration_method")
        if st.button("Fit calibration and evaluate later holdout", use_container_width=True):
            try:
                report, holdout, calibrators = calibrate_multiclass_holdout(model_forecasts, method=calibration_method)
                st.session_state["kfi_calibration_report"] = report
                st.session_state["kfi_calibration_holdout"] = holdout
                st.session_state["kfi_calibrators"] = calibrators
            except ValueError as exc:
                st.warning(str(exc))
        calibration_report = st.session_state.get("kfi_calibration_report")
        calibration_holdout = st.session_state.get("kfi_calibration_holdout")
        if calibration_report:
            x1, x2, x3, x4 = st.columns(4)
            x1.metric("Calibration sample", f'{calibration_report["calibration_n"]:,}')
            x2.metric("Later holdout", f'{calibration_report["holdout_n"]:,}')
            x3.metric("Brier raw → calibrated", f'{calibration_report["raw_brier"]:.4f} → {calibration_report["calibrated_brier"]:.4f}')
            x4.metric("Log loss raw → calibrated", f'{calibration_report["raw_log_loss"]:.4f} → {calibration_report["calibrated_log_loss"]:.4f}')
            st.dataframe(pd.DataFrame([calibration_report]), hide_index=True, use_container_width=True)
            st.download_button("Download calibrated holdout forecasts", calibration_holdout.to_csv(index=False), file_name="kfi_calibrated_holdout.csv", mime="text/csv")
            st.caption("Calibration transforms are fitted on the earlier 70% of the selected model's chronological forecasts and evaluated on the later 30%. Do not use the holdout results to tune the calibrator. Refit only when a new, separate calibration window is available.")
    else:
        st.info("Run the model comparison to create a common chronological forecast set. The benchmark requires enough completed historical matches in the selected competitions.")

elif page == "Data quality":
    st.subheader("Data quality and coverage centre")
    st.markdown("### Persistent database connection")
    startup_db_error = get_last_database_error()
    if startup_db_error:
        st.warning("KFI could not connect to PostgreSQL during startup. The dashboard has loaded using any available local CSV backup; database writes remain disabled until the connection is fixed.")
        st.caption("Connection diagnostic: " + startup_db_error)
        st.info("For Supabase Session Pooler, use the exact host and port shown by Supabase. The pooler username is commonly postgres.<project-ref>, not simply postgres. Check that the password is URL-encoded if it contains reserved characters.")
    if st.button("Test PostgreSQL connection", key="kfi_test_postgres_connection"):
        with st.spinner("Testing the configured database connection…"):
            db_check = check_database_connection()
        st.session_state["kfi_database_check"] = db_check
    db_check = st.session_state.get("kfi_database_check")
    if db_check:
        if db_check.get("connected"):
            st.success(db_check.get("message", "PostgreSQL connection successful."))
            db1, db2 = st.columns(2)
            db1.metric("Database", db_check.get("database", "Connected"))
            db2.metric("Existing KFI tables", len(db_check.get("tables_found", [])))
            st.caption("Existing tables: " + (", ".join(db_check.get("tables_found", [])) or "None yet. Tables are created when KFI writes data."))
        else:
            st.error(db_check.get("message", "PostgreSQL connection failed."))
            if not db_check.get("configured"):
                st.info("Add DATABASE_URL to Streamlit Cloud → Manage app → Settings → Secrets, then reboot the app.")
            else:
                st.info("Check the Supabase host, port, database password, SSL requirements and Streamlit Secrets, then reboot the app.")
    else:
        st.caption("Use this check to verify the Supabase connection without displaying or logging the database password.")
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
    fig.update_layout(template="plotly_white",height=420,margin=dict(l=10,r=10,t=15,b=10))
    st.plotly_chart(fig,use_container_width=True)
    st.markdown("### Data operations and provider health")
    import_report = st.session_state.get("kfi_catalog_import_report", {})
    provider_reports = import_report.get("providers", []) if isinstance(import_report, dict) else []
    if provider_reports:
        provider_health = pd.DataFrame(provider_reports)
        st.dataframe(provider_health, use_container_width=True, hide_index=True)
        failed_providers = int((provider_health.get("status", pd.Series(dtype=str)) == "failed").sum())
        p1, p2, p3 = st.columns(3)
        p1.metric("Providers reporting", len(provider_health))
        p2.metric("Successful providers", int((provider_health.get("status", pd.Series(dtype=str)) == "success").sum()))
        p3.metric("Provider failures", failed_providers)
        if failed_providers:
            st.warning("At least one provider failed during the most recent catalogue import. Review the provider error details above.")
        else:
            st.caption("All providers in the most recent catalogue import reported success. This reflects that import only, not continuous provider uptime.")
    else:
        st.info("No provider import report is available in this session yet. Run Import / refresh fixture catalogue in Data Operations to populate provider diagnostics.")

    st.markdown("### Dataset freshness")
    if "retrieved_at_utc" in fixtures.columns:
        retrieval_times = pd.to_datetime(fixtures["retrieved_at_utc"], errors="coerce", utc=True)
        latest_retrieval = retrieval_times.max()
        stale_count = int((retrieval_times < (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=7))).sum())
        f1, f2, f3 = st.columns(3)
        f1.metric("Latest source retrieval", latest_retrieval.strftime("%d %b %Y %H:%M UTC") if pd.notna(latest_retrieval) else "Unavailable")
        f2.metric("Records older than 7 days", f"{stale_count:,}")
        f3.metric("Records without retrieval time", f"{int(retrieval_times.isna().sum()):,}")
        st.caption("Freshness is based on stored source retrieval timestamps. Older historical records are not necessarily stale; use this indicator alongside fixture dates and provider schedules.")
    else:
        st.info("Retrieval timestamps are not stored in the current fixture dataset. Refresh the catalogue to populate timestamps where providers supply them.")

    st.markdown("### Match-statistics coverage")
    if not stat_history.empty and "fixture_id" in stat_history.columns:
        stats_coverage = stat_history.groupby("fixture_id").size().rename("Statistics rows").reset_index()
        stats_coverage = fixtures[["fixture_id", "league", "country", "status"]].drop_duplicates("fixture_id").merge(
            stats_coverage, on="fixture_id", how="left"
        )
        stats_coverage["Statistics rows"] = stats_coverage["Statistics rows"].fillna(0).astype(int)
        stats_coverage["Statistics available"] = stats_coverage["Statistics rows"] > 0
        s1, s2, s3 = st.columns(3)
        s1.metric("Fixtures with statistics", f'{int(stats_coverage["Statistics available"].sum()):,}')
        s2.metric("Fixtures without statistics", f'{int((~stats_coverage["Statistics available"]).sum()):,}')
        s3.metric("Statistics rows", f"{len(stat_history):,}")
        coverage_by_comp = stats_coverage.groupby(["country", "league"], dropna=False).agg(
            fixtures=("fixture_id", "nunique"),
            with_statistics=("Statistics available", "sum"),
            statistics_rows=("Statistics rows", "sum"),
        ).reset_index()
        coverage_by_comp["Statistics coverage (%)"] = (
            coverage_by_comp["with_statistics"] / coverage_by_comp["fixtures"].replace(0, np.nan) * 100
        )
        st.dataframe(coverage_by_comp.sort_values("Statistics coverage (%)", ascending=False), use_container_width=True, hide_index=True)
        st.caption("Statistics availability means at least one statistics row is stored for a fixture; it does not imply that every metric is populated.")
    else:
        st.info("No fixture-level match statistics are currently stored. Build team histories from the sidebar to collect statistics where supported by configured providers.")

    st.markdown("### Provider coverage and provenance")
    source_field = "data_sources" if "data_sources" in fixtures.columns else "data_source"
    if source_field in fixtures.columns:
        source_view = fixtures[["fixture_id", source_field]].copy()
        if source_field == "data_sources" and "data_source" in fixtures.columns:
            source_view[source_field] = source_view[source_field].replace("", np.nan).fillna(fixtures["data_source"])
        source_view["Provider"] = source_view[source_field].fillna("unknown").astype(str).str.split(";")
        source_view = source_view.explode("Provider")
        provider_coverage = source_view.groupby("Provider").agg(
            represented_fixtures=("fixture_id", "nunique")
        ).reset_index().sort_values("represented_fixtures", ascending=False)
        st.dataframe(provider_coverage, use_container_width=True, hide_index=True)
    else:
        st.info("Provider attribution is not available in the current local dataset.")

    precision_counts = (
        fixtures.get("kickoff_precision", pd.Series("unknown", index=fixtures.index))
        .fillna("unknown").value_counts().rename_axis("Kick-off precision")
        .reset_index(name="Fixtures")
    )
    st.markdown("### Kick-off time precision")
    st.dataframe(precision_counts, use_container_width=True, hide_index=True)

    if "retrieved_at_utc" in fixtures.columns:
        retrieved = pd.to_datetime(fixtures["retrieved_at_utc"], errors="coerce", utc=True).max()
        if pd.notna(retrieved):
            st.caption(f"Latest recorded source retrieval: {retrieved.strftime('%Y-%m-%d %H:%M UTC')}")
        else:
            st.caption("Source retrieval timestamps will appear after the next successful synchronisation.")
    else:
        st.caption("Source retrieval timestamps will appear after the next successful synchronisation.")

    st.markdown("### Historical results readiness")
    completed_mask = (
        fixtures.get("status", pd.Series("", index=fixtures.index)).isin(["FT", "AET", "PEN"])
        & fixtures["home_goals"].notna()
        & fixtures["away_goals"].notna()
    )
    completed = fixtures.loc[completed_mask].copy()
    season_count = completed["season"].nunique() if "season" in completed.columns else 0
    competition_count = completed["league"].nunique() if "league" in completed.columns else 0
    h1, h2, h3 = st.columns(3)
    h1.metric("Completed scored matches", f"{len(completed):,}")
    h2.metric("Seasons represented", f"{min(season_count, 5):,} / 5")
    h3.metric("Competitions represented", f"{competition_count:,}")
    if "season" in fixtures.columns:
        season_source = fixtures.copy()
        season_source["is_completed_scored"] = completed_mask
        season_coverage = season_source.groupby("season", dropna=False).agg(
            fixture_records=("fixture_id", "nunique"),
            completed_scored_matches=("is_completed_scored", "sum"),
            competitions=("league", "nunique"),
            first_seen=("date", "min"),
            last_seen=("date", "max"),
        ).reset_index().sort_values("season")
        st.markdown("### Season coverage")
        st.dataframe(season_coverage, use_container_width=True, hide_index=True)
    else:
        st.warning("Season metadata is not available. Re-import fixtures from the season-aware provider catalogue.")
    if not completed.empty and "season" in completed.columns and "league" in completed.columns:
        season_competition = completed.groupby(["season", "country", "league"], dropna=False).agg(
            completed_matches=("fixture_id", "nunique"),
            first_result=("date", "min"),
            last_result=("date", "max"),
        ).reset_index().sort_values(["season", "completed_matches"], ascending=[False, False])
        st.markdown("### Completed results by season and competition")
        st.dataframe(season_competition, use_container_width=True, hide_index=True)
        st.download_button(
            "Download historical coverage audit",
            season_competition.to_csv(index=False),
            file_name="kfi_historical_coverage_audit.csv",
            mime="text/csv",
        )
    else:
        st.info("No completed scored matches with season and competition metadata are available yet.")

    st.markdown("### Competition coverage in stored data")
    coverage=fixtures.groupby(["country","league"],dropna=False).agg(fixtures=("fixture_id","count"),first_seen=("date","min"),last_seen=("date","max")).reset_index().sort_values("fixtures",ascending=False)
    st.dataframe(coverage,use_container_width=True,hide_index=True)
    st.caption("Coverage is limited to records actually ingested. Five seasons is the ingestion target, not a guarantee of complete historical coverage for every competition. Only completed matches with valid scores are counted as historical results. Confirm provider terms and commercial redistribution rights before launch.")

