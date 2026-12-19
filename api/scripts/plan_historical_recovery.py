"""Preview and execute resumable, staging-only OpenFootball historical recovery."""
from __future__ import annotations
import argparse, hashlib, json, os, sys, uuid
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"src"))

def _csv_set(value):
    values={x.strip() for x in (value or "").split(",") if x.strip()}
    return values or None

def _plan_hash(datasets):
    return hashlib.sha256(json.dumps(datasets,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def _connect():
    try:
        import psycopg
        from psycopg.rows import dict_row
    except ImportError as exc: raise RuntimeError("Install api/requirements.txt for persistent recovery jobs.") from exc
    url=os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")
    if not url: raise RuntimeError("DATABASE_URL or SUPABASE_DB_URL is required.")
    return psycopg.connect(url, row_factory=dict_row)

def _require_staging(args):
    checks={"KFI_ENVIRONMENT":os.getenv("KFI_ENVIRONMENT","").lower()=="staging",
      "KFI_ALLOW_HISTORICAL_BACKFILL":os.getenv("KFI_ALLOW_HISTORICAL_BACKFILL","").lower() in {"1","true","yes"},
      "REFRESH_FULL_CATALOGUE":os.getenv("REFRESH_FULL_CATALOGUE","").lower() in {"1","true","yes"},
      "DATABASE_URL":bool(os.getenv("DATABASE_URL") or os.getenv("SUPABASE_DB_URL")),
      "--confirm-staging":args.confirm_staging}
    missing=[k for k,v in checks.items() if not v]
    if missing: raise RuntimeError("Execution blocked; satisfy staging safeguards: "+", ".join(missing))

def _create_job(datasets):
    job_id=str(uuid.uuid4())
    with _connect() as conn:
        conn.execute("""INSERT INTO kfi_historical_recovery_jobs
          (job_id,provider_id,plan_hash,selected_datasets,total_datasets)
          VALUES (%s,'openfootball',%s,%s::jsonb,%s)""",
          (job_id,_plan_hash(datasets),json.dumps(datasets),len(datasets)))
        with conn.cursor() as cur:
            cur.executemany("""INSERT INTO kfi_historical_recovery_dataset_runs
              (job_id,dataset_url,season,competition_code) VALUES (%s,%s,%s,%s)""",
              [(job_id,d["dataset_url"],d["season"],d["competition_code"]) for d in datasets])
    return job_id

def _load_job(job_id):
    with _connect() as conn:
        row=conn.execute("""SELECT job_id::text,provider_id,plan_hash,selected_datasets,status,total_datasets
          FROM kfi_historical_recovery_jobs WHERE job_id=%s""",(job_id,)).fetchone()
        if not row: raise RuntimeError("Recovery job not found: "+job_id)
        job=dict(row); datasets=job["selected_datasets"]
        if isinstance(datasets,str): datasets=json.loads(datasets)
        if job["provider_id"]!="openfootball" or _plan_hash(datasets)!=job["plan_hash"].strip():
            raise RuntimeError("Persisted recovery plan failed integrity validation.")
        rows=conn.execute("""SELECT dataset_url,season,competition_code,status,attempts
          FROM kfi_historical_recovery_dataset_runs WHERE job_id=%s ORDER BY season,competition_code,dataset_url""",(job_id,)).fetchall()
        if len(rows)!=job["total_datasets"]: raise RuntimeError("Dataset checkpoints do not match declared job size.")
    return job,[dict(x) for x in rows]

def _update_job(job_id,status,finished=False):
    with _connect() as conn:
        conn.execute("""UPDATE kfi_historical_recovery_jobs j SET status=%s,
          started_at=COALESCE(started_at,NOW()),finished_at=CASE WHEN %s THEN NOW() ELSE NULL END,
          completed_datasets=(SELECT COUNT(*) FROM kfi_historical_recovery_dataset_runs d
            WHERE d.job_id=j.job_id AND d.status IN ('completed','missing','empty')),
          failed_datasets=(SELECT COUNT(*) FROM kfi_historical_recovery_dataset_runs d
            WHERE d.job_id=j.job_id AND d.status IN ('failed','download_failed','parse_failed')),updated_at=NOW() WHERE j.job_id=%s""",
          (status,finished,job_id))

def _run_job(job_id):
    from kfi.ingest import sync_fixture_catalog, get_last_catalog_report
    from kfi.recovery import classify_recovery_outcome
    _,checkpoints=_load_job(job_id)
    pending=[x for x in checkpoints if x["status"] not in {"completed","missing","empty"}]
    _update_job(job_id,"running")
    keys=("OPENFOOTBALL_DATASETS","KFI_DATA_PROVIDERS")
    previous={k:os.environ.get(k) for k in keys}; attempts=[]
    try:
        for item in pending:
            url=item["dataset_url"]
            with _connect() as conn:
                conn.execute("""UPDATE kfi_historical_recovery_dataset_runs SET status='running',
                  attempts=attempts+1,started_at=NOW(),finished_at=NULL,error_type=NULL,error_message=NULL,
                  updated_at=NOW() WHERE job_id=%s AND dataset_url=%s""",(job_id,url))
            os.environ["OPENFOOTBALL_DATASETS"]=json.dumps([url]); os.environ["KFI_DATA_PROVIDERS"]="openfootball"
            try:
                count = int(sync_fixture_catalog())
                catalog_report = get_last_catalog_report()
                provider_reports = [item for item in catalog_report.get("providers", [])
                                    if item.get("provider") == "openfootball"]
                outcomes = provider_reports[-1].get("dataset_outcomes", []) if provider_reports else []
                outcome = classify_recovery_outcome(outcomes, url)
                provider_status = outcome["status"]
                # The recovery table's constrained status vocabulary stores all
                # terminal provider failures as "failed"; preserve the precise
                # download/parse classification in error_type for diagnostics.
                status = "failed" if provider_status in {"download_failed", "parse_failed"} else provider_status
                err_type = outcome.get("error_type") or (provider_status if status == "failed" else None)
                err_msg = outcome.get("error_message")
                imported = int(outcome.get("fixtures_imported", count))
            except Exception as exc:
                catalog_report = get_last_catalog_report()
                provider_reports = [item for item in catalog_report.get("providers", [])
                                    if item.get("provider") == "openfootball"]
                outcomes = provider_reports[-1].get("dataset_outcomes", []) if provider_reports else []
                outcome = classify_recovery_outcome(outcomes, url)
                provider_status = outcome["status"]
                status = "failed" if provider_status in {"download_failed", "parse_failed"} else provider_status
                err_type = outcome.get("error_type") or (provider_status if status == "failed" else type(exc).__name__)
                err_msg = outcome.get("error_message") or str(exc)[:500]
                imported = int(outcome.get("fixtures_imported", 0))
            with _connect() as conn:
                conn.execute("""UPDATE kfi_historical_recovery_dataset_runs SET status=%s,fixtures_imported=%s,
                  error_type=%s,error_message=%s,finished_at=NOW(),updated_at=NOW()
                  WHERE job_id=%s AND dataset_url=%s""",(status,imported,err_type,err_msg,job_id,url))
            attempts.append({"dataset_url":url,"status":status,"fixtures_imported":imported,"error_type":err_type})
    finally:
        for k,v in previous.items():
            if v is None: os.environ.pop(k,None)
            else: os.environ[k]=v
    _,rows=_load_job(job_id)
    failed=sum(x["status"] in {"failed","download_failed","parse_failed"} for x in rows)
    remaining=sum(x["status"] in {"pending","running"} for x in rows)
    completed=sum(x["status"] in {"completed","missing","empty"} for x in rows)
    has_gaps=any(x["status"] in {"missing","empty"} for x in rows)
    status="failed" if failed else "running" if remaining else "completed_with_gaps" if has_gaps else "completed"
    _update_job(job_id,status,status!="running")
    return {"job_id":job_id,"status":status,"total_datasets":len(rows),"completed_datasets":completed,
      "failed_datasets":failed,"remaining_datasets":remaining,"attempts_this_run":attempts}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seasons"); parser.add_argument("--competitions")
    parser.add_argument("--max-datasets",type=int,default=100)
    parser.add_argument("--execute",action="store_true")
    parser.add_argument("--resume-job"); parser.add_argument("--confirm-staging",action="store_true")
    args=parser.parse_args(argv)
    from kfi.providers import OpenFootballClient
    from kfi.recovery import plan_historical_recovery
    if not args.execute and not args.resume_job:
        plan=plan_historical_recovery(OpenFootballClient.dataset_urls(),seasons=_csv_set(args.seasons),
          competitions=_csv_set(args.competitions),max_datasets=args.max_datasets)
        plan["execution_requested"]=False; print(json.dumps(plan,indent=2)); return 0
    try:
        _require_staging(args)
        if args.resume_job:
            job_id=str(uuid.UUID(args.resume_job)); _load_job(job_id)
        else:
            plan=plan_historical_recovery(OpenFootballClient.dataset_urls(),seasons=_csv_set(args.seasons),
              competitions=_csv_set(args.competitions),max_datasets=args.max_datasets)
            if not plan["datasets"] or plan["truncated"]: raise RuntimeError("Execution requires a non-empty, non-truncated plan.")
            job_id=_create_job(plan["datasets"])
        print(json.dumps(_run_job(job_id),indent=2)); return 0
    except Exception as exc: parser.error(str(exc))
    return 2

if __name__=="__main__": raise SystemExit(main())
