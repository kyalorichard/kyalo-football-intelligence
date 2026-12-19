"""Leakage-aware, deterministic pre-match feature snapshots for KFI."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from .models import calculate_elo_ratings, prior_fixture_mask

FEATURE_SET = "kfi_match_context"
FEATURE_SET_VERSION = "1.0.0"
COMPLETED_STATUSES = {"FT", "AET", "PEN"}


def _valid_completed_history(history: pd.DataFrame) -> pd.DataFrame:
    required = {"date", "home_id", "away_id", "home_goals", "away_goals"}
    if history is None or history.empty or not required.issubset(history.columns):
        return pd.DataFrame(columns=sorted(required))
    data = history.copy()
    data["date"] = pd.to_datetime(data["date"], format="mixed", errors="coerce", utc=True)
    for column in ("home_id", "away_id", "home_goals", "away_goals"):
        data[column] = pd.to_numeric(data[column], errors="coerce")
    data = data.dropna(subset=["date", "home_id", "away_id", "home_goals", "away_goals"])
    if "status" in data:
        finished = data["status"].astype(str).str.upper().isin(COMPLETED_STATUSES)
        # Score-bearing legacy records may not carry a canonical status.
        data = data.loc[finished | data["status"].isna() | data["status"].astype(str).eq("")]
    return data


def _team_form(history: pd.DataFrame, team_id: int, n: int = 5) -> tuple[float | None, int]:
    if history.empty:
        return None, 0
    home = history.loc[history["home_id"].eq(team_id),
                       ["date", "home_goals", "away_goals"]].rename(
                           columns={"home_goals": "scored", "away_goals": "conceded"})
    away = history.loc[history["away_id"].eq(team_id),
                       ["date", "away_goals", "home_goals"]].rename(
                           columns={"away_goals": "scored", "home_goals": "conceded"})
    matches = pd.concat([home, away], ignore_index=True).sort_values("date", kind="stable").tail(n)
    if matches.empty:
        return None, 0
    points = np.where(matches["scored"] > matches["conceded"], 3,
                      np.where(matches["scored"] == matches["conceded"], 1, 0))
    return float(points.mean()), int(len(matches))


def _source_references(history: pd.DataFrame) -> list[dict]:
    refs = {}
    if "_kfi_source_provenance" in history:
        for value in history["_kfi_source_provenance"].tolist():
            if isinstance(value, str):
                try:
                    value = json.loads(value)
                except (TypeError, ValueError):
                    value = []
            if not isinstance(value, (list, tuple)):
                continue
            for item in value:
                if not isinstance(item, dict):
                    continue
                ref = {
                    "provider_id": item.get("provider_id"),
                    "source_id": item.get("source_id"),
                    "source_payload_hash": item.get("source_payload_hash"),
                    # Preserve real source-availability timestamps only when the
                    # provider supplied them. Never infer publication time from kickoff.
                    "published_at": item.get("published_at"),
                    "retrieved_at": item.get("retrieved_at") or item.get("observed_at"),
                }
                if ref["provider_id"] and ref["source_id"]:
                    key = (ref["provider_id"], ref["source_id"], ref["source_payload_hash"])
                    refs[key] = ref
    return [refs[key] for key in sorted(refs, key=lambda x: tuple(str(v or "") for v in x))]


def build_fixture_feature_snapshot(fixture: dict, history: pd.DataFrame) -> dict:
    """Build one deterministic feature snapshot using completed matches strictly before kickoff."""
    if fixture.get("fixture_id") is None:
        raise ValueError("fixture_id is required.")
    if fixture.get("home_id") is None or fixture.get("away_id") is None:
        raise ValueError("home_id and away_id are required.")
    kickoff = pd.to_datetime(fixture.get("date"), errors="coerce", utc=True)
    if pd.isna(kickoff):
        raise ValueError("A valid fixture date/kickoff is required.")

    clean = _valid_completed_history(history)
    eligible = prior_fixture_mask(clean, {
        "date": kickoff,
        "kickoff_precision": fixture.get("kickoff_precision"),
    })
    prior = clean.loc[eligible].copy()
    if "league_id" in fixture and fixture.get("league_id") is not None and "league_id" in prior:
        prior = prior.loc[prior["league_id"].astype(str).eq(str(fixture["league_id"]))].copy()

    home_id, away_id = int(fixture["home_id"]), int(fixture["away_id"])
    home_rows = prior.loc[prior["home_id"].eq(home_id) | prior["away_id"].eq(home_id)]
    away_rows = prior.loc[prior["home_id"].eq(away_id) | prior["away_id"].eq(away_id)]
    home_form, home_form_n = _team_form(prior, home_id)
    away_form, away_form_n = _team_form(prior, away_id)
    ratings = calculate_elo_ratings(prior)
    home_goals_for = pd.concat([
        home_rows.loc[home_rows["home_id"].eq(home_id), "home_goals"],
        home_rows.loc[home_rows["away_id"].eq(home_id), "away_goals"],
    ], ignore_index=True)
    home_goals_against = pd.concat([
        home_rows.loc[home_rows["home_id"].eq(home_id), "away_goals"],
        home_rows.loc[home_rows["away_id"].eq(home_id), "home_goals"],
    ], ignore_index=True)
    away_goals_for = pd.concat([
        away_rows.loc[away_rows["home_id"].eq(away_id), "home_goals"],
        away_rows.loc[away_rows["away_id"].eq(away_id), "away_goals"],
    ], ignore_index=True)
    away_goals_against = pd.concat([
        away_rows.loc[away_rows["home_id"].eq(away_id), "away_goals"],
        away_rows.loc[away_rows["away_id"].eq(away_id), "home_goals"],
    ], ignore_index=True)

    def mean_or_none(values):
        numeric = pd.to_numeric(values, errors="coerce").dropna()
        return round(float(numeric.mean()), 6) if len(numeric) else None

    features = {
        "home_team_matches": int(len(home_rows)),
        "away_team_matches": int(len(away_rows)),
        "competition_history_matches": int(len(prior)),
        "home_form_points_per_match_last5": round(home_form, 6) if home_form is not None else None,
        "away_form_points_per_match_last5": round(away_form, 6) if away_form is not None else None,
        "home_form_matches": home_form_n,
        "away_form_matches": away_form_n,
        "home_goals_for_avg": mean_or_none(home_goals_for),
        "home_goals_against_avg": mean_or_none(home_goals_against),
        "away_goals_for_avg": mean_or_none(away_goals_for),
        "away_goals_against_avg": mean_or_none(away_goals_against),
        "home_elo": round(float(ratings.get(home_id, 1500.0)), 6),
        "away_elo": round(float(ratings.get(away_id, 1500.0)), 6),
        "elo_difference": round(float(ratings.get(home_id, 1500.0) - ratings.get(away_id, 1500.0)), 6),
    }
    if prior.empty:
        as_of = kickoff
    else:
        as_of = pd.to_datetime(prior["date"], utc=True).max()
    source_refs = _source_references(prior)
    identity = {
        "feature_set": FEATURE_SET,
        "feature_set_version": FEATURE_SET_VERSION,
        "entity_type": "fixture",
        "entity_id": str(fixture["fixture_id"]),
        "as_of": as_of.isoformat(),
        "kickoff_at": kickoff.isoformat(),
        "feature_values": features,
        "source_refs": source_refs,
    }
    digest = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()
    return {
        "snapshot_hash": digest,
        **identity,
        "computed_at": datetime.now(timezone.utc).isoformat(),
    }


def persist_feature_snapshot(conn, snapshot: dict) -> bool:
    """Persist a feature snapshot to the migration-016 contract; return whether it was new."""
    as_of = pd.to_datetime(snapshot["as_of"], utc=True)
    kickoff = pd.to_datetime(snapshot["kickoff_at"], utc=True)
    if as_of > kickoff:
        raise ValueError("Feature snapshot as_of cannot be after kickoff_at.")
    cursor = conn.execute(
        """INSERT INTO kfi_feature_snapshots
           (snapshot_hash, feature_set, feature_set_version, entity_type, entity_id,
            as_of, kickoff_at, feature_values, source_refs, computed_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s)
           ON CONFLICT (snapshot_hash) DO NOTHING""",
        (snapshot["snapshot_hash"], snapshot["feature_set"], snapshot["feature_set_version"],
         snapshot["entity_type"], snapshot["entity_id"], as_of.to_pydatetime(),
         kickoff.to_pydatetime(), json.dumps(snapshot["feature_values"], allow_nan=False),
         json.dumps(snapshot["source_refs"], allow_nan=False),
         pd.to_datetime(snapshot["computed_at"], utc=True).to_pydatetime()),
    )
    return getattr(cursor, "rowcount", 0) == 1


EXPECTED_FEATURES = (
    "home_team_matches", "away_team_matches", "competition_history_matches",
    "home_form_points_per_match_last5", "away_form_points_per_match_last5",
    "home_form_matches", "away_form_matches", "home_goals_for_avg",
    "home_goals_against_avg", "away_goals_for_avg", "away_goals_against_avg",
    "home_elo", "away_elo", "elo_difference",
)


def audit_feature_snapshot(snapshot: dict) -> dict:
    """Return feature completeness and source-availability evidence without guessing.

    Historical source references often lack publication/observation timestamps.
    Such references are reported as unknown, never assigned kickoff or retrieval
    time inferred from the fixture.
    """
    values = snapshot.get("feature_values") or snapshot.get("values") or {}
    if not isinstance(values, dict):
        values = {}
    missing = [name for name in EXPECTED_FEATURES if values.get(name) is None]
    refs = snapshot.get("source_refs") or []
    if not isinstance(refs, list):
        refs = []
    source_times = []
    unknown_source_times = 0
    for ref in refs:
        if not isinstance(ref, dict):
            unknown_source_times += 1
            continue
        published = ref.get("published_at")
        retrieved = ref.get("retrieved_at") or ref.get("observed_at")
        if published or retrieved:
            source_times.append({
                "provider_id": ref.get("provider_id"),
                "source_id": ref.get("source_id"),
                "published_at": published,
                "retrieved_at": retrieved,
                "availability_basis": "provider_timestamp",
            })
        else:
            unknown_source_times += 1
    total = len(EXPECTED_FEATURES)
    return {
        "snapshot_hash": snapshot.get("snapshot_hash"),
        "feature_set": snapshot.get("feature_set"),
        "feature_set_version": snapshot.get("feature_set_version"),
        "entity_id": snapshot.get("entity_id"),
        "as_of": snapshot.get("as_of"),
        "kickoff_at": snapshot.get("kickoff_at"),
        "expected_feature_count": total,
        "available_feature_count": total - len(missing),
        "missing_feature_count": len(missing),
        "missing_features": missing,
        "feature_completeness": round((total - len(missing)) / total, 6) if total else 1.0,
        "source_reference_count": len(refs),
        "source_timestamped_count": len(source_times),
        "source_availability_unknown_count": unknown_source_times,
        "source_availability_status": (
            "timestamped" if refs and unknown_source_times == 0
            else "partially_timestamped" if source_times
            else "unknown"
        ),
        "source_availability_evidence": source_times,
        "temporal_order_valid": bool(snapshot.get("as_of") and snapshot.get("kickoff_at")
                                     and pd.to_datetime(snapshot["as_of"], utc=True)
                                     <= pd.to_datetime(snapshot["kickoff_at"], utc=True)),
    }


def summarize_feature_snapshot_audits(audits: list[dict]) -> dict:
    """Aggregate snapshot diagnostics while preserving unknown temporal lineage."""
    count = len(audits)
    if not count:
        return {
            "snapshots_audited": 0, "mean_feature_completeness": None,
            "snapshots_with_missing_features": 0, "temporal_order_violations": 0,
            "source_availability_unknown_snapshots": 0,
            "source_availability_timestamped_snapshots": 0,
        }
    return {
        "snapshots_audited": count,
        "mean_feature_completeness": round(
            sum(item["feature_completeness"] for item in audits) / count, 6
        ),
        "snapshots_with_missing_features": sum(item["missing_feature_count"] > 0 for item in audits),
        "temporal_order_violations": sum(not item["temporal_order_valid"] for item in audits),
        "source_availability_unknown_snapshots": sum(
            item["source_availability_status"] == "unknown" for item in audits
        ),
        "source_availability_timestamped_snapshots": sum(
            item["source_availability_status"] == "timestamped" for item in audits
        ),
        "source_availability_partially_timestamped_snapshots": sum(
            item["source_availability_status"] == "partially_timestamped" for item in audits
        ),
        "note": "Unknown source publication/observation time is not inferred from fixture kickoff.",
    }
