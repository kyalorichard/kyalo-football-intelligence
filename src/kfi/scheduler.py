"""Separate daily scheduler process. Run with: python -m kfi.scheduler"""
from datetime import date, timedelta
import logging, os, time
from apscheduler.schedulers.blocking import BlockingScheduler
from .ingest import sync_date, sync_team_history
from .storage import load_fixtures

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
LOG = logging.getLogger("kfi.scheduler")


def daily_pipeline():
    days_ahead = int(os.getenv("SYNC_DAYS_AHEAD", "3"))
    timezone = os.getenv("DEFAULT_TIMEZONE", "Africa/Nairobi")
    total = 0
    for offset in range(days_ahead + 1):
        target = (date.today() + timedelta(days=offset)).isoformat()
        try:
            count = sync_date(target, timezone)
            total += count
            LOG.info("Synced %s fixtures for %s", count, target)
            time.sleep(1)
        except Exception:
            LOG.exception("Fixture sync failed for %s", target)
    df = load_fixtures()
    upcoming = df[df.status.isin(["NS", "TBD"])].sort_values("date").head(int(os.getenv("MAX_TEAMS_PER_RUN", "20")))
    team_ids = set(upcoming.home_id.dropna().astype(int)) | set(upcoming.away_id.dropna().astype(int))
    if team_ids:
        try:
            n, _ = sync_team_history(team_ids, last=int(os.getenv("HISTORY_LAST_MATCHES", "8")), include_stats=False)
            LOG.info("Updated recent history: %s fixtures across %s teams", n, len(team_ids))
        except Exception:
            LOG.exception("Team history sync failed")
    LOG.info("Daily pipeline complete; %s fixture rows fetched", total)


if __name__ == "__main__":
    scheduler = BlockingScheduler(timezone=os.getenv("SCHEDULER_TIMEZONE", "UTC"))
    scheduler.add_job(daily_pipeline, "cron", hour=int(os.getenv("SYNC_HOUR_UTC", "2")), minute=15, id="daily-football-ingestion", max_instances=1, coalesce=True)
    LOG.info("Scheduler active; daily run at %02d:15 UTC", int(os.getenv("SYNC_HOUR_UTC", "2")))
    daily_pipeline()
    scheduler.start()
