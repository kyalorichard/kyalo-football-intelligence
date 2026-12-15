"""Fixture scheduler and one-shot pipeline entry point.

Scheduled GitHub Actions usage:
    python -m kfi.scheduler --run-once
Long-running scheduler usage:
    python -m kfi.scheduler
"""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import argparse
import logging
import os
import time
import json

from apscheduler.schedulers.blocking import BlockingScheduler

from .ingest import sync_date, sync_team_history, sync_fixture_catalog, get_last_catalog_report
from .storage import load_fixtures
from .prediction_pipeline import run_prediction_cycle
from .operations import tracked_operation

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("kfi.scheduler")


def _pipeline_today(timezone_name: str, now: datetime | None = None) -> date:
    """Resolve the calendar date in the configured operating timezone."""
    try:
        zone = ZoneInfo(timezone_name)
    except Exception as exc:
        raise ValueError(f"Invalid DEFAULT_TIMEZONE: {timezone_name}") from exc
    instant = now or datetime.now(timezone.utc)
    if instant.tzinfo is None:
        raise ValueError("The scheduler clock must be timezone-aware.")
    return instant.astimezone(zone).date()


def historical_backfill_enabled() -> bool:
    """Require separate explicit opt-ins before importing a full historical catalogue."""
    requested = os.getenv("REFRESH_FULL_CATALOGUE", "false").strip().lower() in {"1", "true", "yes"}
    authorized = os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "false").strip().lower() in {"1", "true", "yes"}
    return requested and authorized


def catalogue_quality_summary(provider_reports: list[dict]) -> list[dict]:
    """Summarize historical dataset completeness without hiding partial imports."""
    summaries = []
    for item in provider_reports:
        requested = int(item.get("datasets_requested") or 0)
        loaded = int(item.get("datasets_loaded") or 0)
        summaries.append({
            "provider": item.get("provider", "unknown"),
            "status": item.get("status", "unknown"),
            "datasets_requested": requested,
            "datasets_loaded": loaded,
            "datasets_missing": int(item.get("datasets_missing") or 0),
            "datasets_download_failed": int(item.get("datasets_download_failed") or 0),
            "datasets_parse_failed": int(item.get("datasets_parse_failed") or 0),
            "datasets_empty": int(item.get("datasets_empty") or 0),
            "error_count": int(item.get("error_count") or 0),
            "fixtures_rejected": int(item.get("fixtures_rejected") or 0),
            "dataset_representation_pct": round(100 * loaded / requested, 1) if requested else None,
        })
    return summaries


def run_ai_intelligence_stage():
    """Run opt-in AI enrichment and market-model research without changing forecasts."""
    from .ai_pipeline import run_ai_intelligence_cycle
    return run_ai_intelligence_cycle()


@tracked_operation("ai_intelligence_cycle")
def tracked_ai_intelligence_stage():
    return run_ai_intelligence_stage()


@tracked_operation("prediction_generation")
def run_prediction_stage():
    """Reconcile completed forecasts and generate eligible upcoming forecasts."""
    report = run_prediction_cycle()
    prediction_report = report.get("predictions", {})
    LOG.info(
        "Prediction cycle completed: generated=%s skipped_existing=%s "
        "skipped_history=%s skipped_invalid=%s reconciled=%s model=%s",
        prediction_report.get("generated", 0),
        prediction_report.get("skipped_existing", 0),
        prediction_report.get("skipped_history", 0),
        prediction_report.get("skipped_invalid", 0),
        report.get("reconciled", 0),
        prediction_report.get("model_version", "not_run"),
    )
    if prediction_report.get("message"):
        LOG.warning("Prediction cycle: %s", prediction_report["message"])
    return report


@tracked_operation("fixture_refresh")
def daily_pipeline():
    """Refresh current-season catalogue, near-term fixtures and recent team history."""
    timezone = os.getenv("DEFAULT_TIMEZONE", "Africa/Nairobi")
    pipeline_date = _pipeline_today(timezone)
    catalogue_succeeded = False
    catalogue_error = None
    catalogue_report = {}
    date_sync_succeeded = False
    # Historical backfills require two independent, explicit opt-ins. This protects
    # production/staging databases from accidental multi-season imports.
    refresh_requested = os.getenv("REFRESH_FULL_CATALOGUE", "false").strip().lower() in {"1", "true", "yes"}
    backfill_authorized = os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "false").strip().lower() in {"1", "true", "yes"}
    refresh_full_catalogue = historical_backfill_enabled()
    if refresh_requested and not backfill_authorized:
        LOG.warning("Historical catalogue refresh requested but blocked: set KFI_ALLOW_HISTORICAL_BACKFILL=true only after verifying the target database is staging.")
    if refresh_full_catalogue:
        try:
            count = sync_fixture_catalog()
            catalogue_report = get_last_catalog_report()
            provider_reports = catalogue_report.get("providers", [])
            failed_providers = [
                item.get("provider", "unknown")
                for item in provider_reports if item.get("status") == "failed"
            ]
            catalogue_succeeded = count > 0 and not failed_providers
            LOG.info(
                "Historical catalogue refresh: fixtures=%s saved_or_merged=%s providers=%s",
                count,
                catalogue_report.get("fixtures_saved_or_merged", "not reported"),
                catalogue_report.get("successful_sources", []),
            )
            for item in provider_reports:
                LOG.info(
                    "Catalogue provider=%s status=%s seasons=%s datasets_loaded=%s/%s "
                    "missing=%s download_failed=%s parse_failed=%s empty=%s errors=%s "
                    "fixtures_rejected=%s record_errors=%s rows=%s",
                    item.get("provider"), item.get("status"),
                    ",".join(item.get("seasons_requested", [])) or "not reported",
                    item.get("datasets_loaded", "—"), item.get("datasets_requested", "—"),
                    item.get("datasets_missing", "—"),
                    item.get("datasets_download_failed", "—"),
                    item.get("datasets_parse_failed", "—"),
                    item.get("datasets_empty", "—"),
                    item.get("error_count", "—"),
                    item.get("fixtures_rejected", "—"),
                    item.get("record_error_count", "—"),
                    item.get("catalogue_fixture_rows", item.get("fixtures_returned", "—")),
                )
                for dataset in item.get("dataset_outcomes", []):
                    if dataset.get("records_skipped"):
                        LOG.warning(
                            "Provider record diagnostics: season=%s competition=%s "
                            "dataset=%s received=%s skipped=%s examples=%s",
                            dataset.get("season"), dataset.get("competition_code"),
                            dataset.get("dataset_url"), dataset.get("records_received"),
                            dataset.get("records_skipped"),
                            json.dumps(dataset.get("record_errors", [])[:5], default=str),
                        )
            if failed_providers:
                catalogue_error = "Catalogue providers failed: " + ", ".join(failed_providers)
            elif not catalogue_succeeded:
                catalogue_error = f"Catalogue refresh returned no usable fixtures (reported count: {count})."
            if any(item.get("status") == "partial" for item in provider_reports):
                LOG.warning("Historical catalogue import is partial; inspect provider dataset diagnostics.")
        except Exception as exc:
            catalogue_error = f"{type(exc).__name__}: {exc}"
            LOG.exception("Historical catalogue refresh failed; near-term updates will still be attempted")
    else:
        LOG.info("Skipping full historical catalogue download; running near-term fixture and result refresh only")

    days_ahead = max(0, int(os.getenv("SYNC_DAYS_AHEAD", "3")))
    total = 0
    for offset in range(days_ahead + 1):
        target = (pipeline_date + timedelta(days=offset)).isoformat()
        try:
            # The full catalogue refresh above already imported OpenFootball.
            # Avoid downloading every season file again for each date in this loop.
            count = sync_date(target, timezone, skip_sources={"openfootball"})
            date_sync_succeeded = count > 0 or date_sync_succeeded
            total += count
            LOG.info("Synced %s fixtures for %s", count, target)
            time.sleep(1)
        except Exception:
            LOG.exception("Fixture sync failed for %s", target)

    if refresh_full_catalogue and not catalogue_succeeded:
        raise RuntimeError(
            "Historical catalogue refresh did not complete successfully. "
            + (catalogue_error or "No usable catalogue import was recorded.")
            + " Near-term date syncs were attempted, but this run must be treated as a failed historical backfill."
        )
    if not refresh_full_catalogue and not date_sync_succeeded:
        raise RuntimeError(
            "Automated fixture refresh failed: all date-level provider syncs failed. "
            "Review the preceding provider errors in the GitHub Actions log."
        )

    df = load_fixtures()
    if df.empty or not {"status", "home_id", "away_id"}.issubset(df.columns):
        raise RuntimeError(
            "Fixture refresh did not produce a usable persisted fixture catalogue. "
            "Check provider responses and PostgreSQL write diagnostics."
        )

    upcoming = df[df.status.isin(["NS", "TBD"])].sort_values("date").head(
        int(os.getenv("MAX_TEAMS_PER_RUN", "20"))
    )
    team_ids = set(upcoming.home_id.dropna().astype(int)) | set(
        upcoming.away_id.dropna().astype(int)
    )
    if team_ids:
        try:
            n, _ = sync_team_history(
                team_ids,
                last=int(os.getenv("HISTORY_LAST_MATCHES", "8")),
                include_stats=False,
            )
            LOG.info("Updated recent history: %s fixtures across %s teams", n, len(team_ids))
        except Exception:
            LOG.exception("Team history sync failed")
    # Run forecasts only after fixture and history updates have been persisted.
    # Insufficient historical coverage is reported as skipped by the pipeline;
    # unexpected generation or persistence errors fail the scheduled workflow.
    try:
        run_prediction_stage()
    except Exception as exc:
        LOG.exception("Prediction generation failed after fixture refresh")
        raise RuntimeError("Fixture refresh completed, but prediction generation failed.") from exc

    ai_report = {"status": "disabled"}
    ai_enabled = any(
        os.getenv(name, "").strip().lower() in {"1", "true", "yes"}
        for name in ("KFI_NEWS_ENRICHMENT_ENABLED", "KFI_ML_RESEARCH_ENABLED")
    )
    if ai_enabled:
        try:
            ai_report = tracked_ai_intelligence_stage()
            LOG.info("AI intelligence cycle completed: news=%s models=%s",
                     ai_report.get("news", {}).get("status"),
                     ai_report.get("models", {}).get("status"))
        except Exception:
            LOG.exception("Optional AI intelligence stage failed; production forecasts remain unchanged")
            ai_report = {"status": "failed", "production_model_unchanged": True}
    LOG.info("Daily pipeline complete; %s date-level fixture rows fetched", total)
    return {
        "records_processed": int(total),
        "historical_catalogue": {
            "enabled": refresh_full_catalogue,
            "status": ("partial" if any(item.get("status") == "partial" for item in catalogue_report.get("providers", [])) else "success") if catalogue_succeeded else ("failed" if refresh_full_catalogue else "skipped"),
            "fixtures_retrieved": catalogue_report.get("fixtures_retrieved", 0),
            "fixtures_saved_or_merged": catalogue_report.get("fixtures_saved_or_merged", 0),
            "providers": catalogue_report.get("providers", []),
            "quality_summary": catalogue_quality_summary(catalogue_report.get("providers", [])),
            "error": catalogue_error,
        },
        "date_sync": {"fixtures_retrieved": int(total), "days_attempted": days_ahead + 1},
        "prediction_cycle": "completed",
        "ai_intelligence": ai_report,
    }


def main():
    parser = argparse.ArgumentParser(description="Kyalo Football Intelligence fixture scheduler")
    parser.add_argument(
        "--run-once",
        action="store_true",
        help="Run one complete refresh and exit (for GitHub Actions).",
    )
    args = parser.parse_args()

    if args.run_once:
        daily_pipeline()
        return

    scheduler = BlockingScheduler(timezone=os.getenv("SCHEDULER_TIMEZONE", "UTC"))
    run_hour = int(os.getenv("SYNC_HOUR_UTC", "2"))
    scheduler.add_job(
        daily_pipeline,
        "cron",
        hour=run_hour,
        minute=15,
        id="daily-football-ingestion",
        max_instances=1,
        coalesce=True,
    )
    LOG.info("Scheduler active; daily run at %02d:15 UTC", run_hour)
    daily_pipeline()
    scheduler.start()


if __name__ == "__main__":
    main()
