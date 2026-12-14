"""Preview or explicitly execute a bounded OpenFootball historical recovery.

Default behaviour is preview-only. Execution requires a staging marker, two
explicit backfill flags, a configured database, and --confirm-staging.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))


def _csv_set(value: str | None) -> set[str] | None:
    values = {item.strip() for item in (value or "").split(",") if item.strip()}
    return values or None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons", help="Comma-separated season labels, e.g. 2023-24,2024-25")
    parser.add_argument("--competitions", help="Comma-separated OpenFootball codes, e.g. en.1,de.1")
    parser.add_argument("--max-datasets", type=int, default=100, help="Maximum datasets (1–250)")
    parser.add_argument("--execute", action="store_true", help="Execute the selected import; default is preview only")
    parser.add_argument("--confirm-staging", action="store_true", help="Explicitly confirm DATABASE_URL targets staging")
    args = parser.parse_args(argv)

    from kfi.providers import OpenFootballClient
    from kfi.recovery import plan_historical_recovery

    plan = plan_historical_recovery(
        OpenFootballClient.dataset_urls(),
        seasons=_csv_set(args.seasons),
        competitions=_csv_set(args.competitions),
        max_datasets=args.max_datasets,
    )
    plan["execution_requested"] = bool(args.execute)
    if not args.execute:
        print(json.dumps(plan, indent=2))
        return 0

    required = {
        "KFI_ENVIRONMENT": os.getenv("KFI_ENVIRONMENT", "").strip().lower() == "staging",
        "KFI_ALLOW_HISTORICAL_BACKFILL": os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL", "").strip().lower() in {"1", "true", "yes"},
        "REFRESH_FULL_CATALOGUE": os.getenv("REFRESH_FULL_CATALOGUE", "").strip().lower() in {"1", "true", "yes"},
        "DATABASE_URL": bool(os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")),
        "--confirm-staging": args.confirm_staging,
    }
    blocked = [key for key, enabled in required.items() if not enabled]
    if blocked:
        parser.error("Execution blocked; satisfy staging safeguards: " + ", ".join(blocked))
    if not plan["datasets"]:
        parser.error("No datasets matched the selected filters.")
    if plan["truncated"]:
        parser.error("Plan exceeds the selected dataset limit; narrow filters or raise --max-datasets (maximum 250).")

    # Scope this process to the selected OpenFootball datasets only. The
    # ordinary ingestion path validates, attaches provenance, merges and
    # upserts records idempotently.
    previous = {
        key: os.environ.get(key)
        for key in ("OPENFOOTBALL_DATASETS", "KFI_DATA_PROVIDERS")
    }
    try:
        os.environ["OPENFOOTBALL_DATASETS"] = json.dumps(
            [item["dataset_url"] for item in plan["datasets"]]
        )
        os.environ["KFI_DATA_PROVIDERS"] = "openfootball"
        from kfi.ingest import sync_fixture_catalog
        plan["fixtures_retrieved"] = sync_fixture_catalog()
        plan["execution_status"] = "completed"
    except Exception as exc:
        plan["execution_status"] = "failed"
        plan["error_type"] = type(exc).__name__
        plan["error"] = str(exc)[:500]
        print(json.dumps(plan, indent=2))
        return 1
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    print(json.dumps(plan, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
