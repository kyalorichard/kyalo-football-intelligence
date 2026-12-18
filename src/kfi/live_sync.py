"""Dedicated Sportmonks live-score poller.

Run once with: python -m kfi.live_sync --once
Run continuously with: python -m kfi.live_sync
"""
from __future__ import annotations

import argparse
import logging
import os
import time

from .ingest import sync_live_scores

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
LOG = logging.getLogger("kfi.live_sync")


def run_once():
    report = sync_live_scores()
    LOG.info(
        "Sportmonks live sync completed: received=%s saved_or_merged=%s",
        report.get("fixtures_received", 0),
        report.get("fixtures_saved_or_merged", 0),
    )
    return report


def main():
    parser = argparse.ArgumentParser(description="KFI Sportmonks live-score poller")
    parser.add_argument("--once", action="store_true", help="Run one sync and exit")
    parser.add_argument(
        "--interval",
        type=int,
        default=max(30, int(os.getenv("KFI_LIVE_POLL_SECONDS", "60"))),
        help="Polling interval in seconds (minimum 30)",
    )
    args = parser.parse_args()
    if args.once:
        run_once()
        return
    interval = max(30, args.interval)
    LOG.info("Starting KFI live-score poller; interval=%s seconds", interval)
    while True:
        started = time.monotonic()
        try:
            run_once()
        except Exception:
            LOG.exception("Sportmonks live-score sync failed; will retry next cycle")
        elapsed = time.monotonic() - started
        time.sleep(max(1, interval - elapsed))


if __name__ == "__main__":
    main()
