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


@tracked_operation("prediction_cycle")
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
    date_sync_succeeded = False
    refresh_full_catalogue = os.getenv("REFRESH_FULL_CATALOGUE", "true").strip().lower() in {"1", "true", "yes"}
    if refresh_full_catalogue:
        try:
            count = sync_fixture_catalog()
            catalogue_succeeded = count > 0
            report = get_last_catalog_report()
            LOG.info(
                "Catalogue refresh completed: %s fixtures retrieved; providers=%s",
                count, report.get("successful_sources", [])
            )
        except Exception:
            LOG.exception("Current-season catalogue refresh failed; continuing with date-level updates")
    else:
        LOG.info("Skipping full-season catalogue download; running near-term fixture and result refresh only")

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

    if not catalogue_succeeded and not date_sync_succeeded:
        raise RuntimeError(
            "Automated fixture refresh failed: catalogue import and all date-level provider syncs failed. "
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

    LOG.info("Daily pipeline complete; %s date-level fixture rows fetched", total)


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
