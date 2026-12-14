# KFI operational resilience: backup, monitoring and recovery

## Automated PostgreSQL backups

The `.github/workflows/postgres-backup.yml` workflow creates a PostgreSQL custom-format dump every day at 02:35 UTC and supports manual execution. It streams the dump directly to S3 using server-side AES-256 encryption; no database dump is written to the GitHub runner filesystem.

Configure these GitHub repository settings before enabling the workflow:

- Secret `DATABASE_URL`: production PostgreSQL connection URL with backup/read permissions.
- Secret `KFI_BACKUP_AWS_ROLE_ARN`: AWS IAM role ARN trusted for GitHub Actions OIDC.
- Variable `KFI_BACKUP_AWS_REGION`: AWS region containing the backup bucket.
- Variable `KFI_BACKUP_BUCKET`: dedicated private S3 bucket name.

The IAM role should be restricted to `s3:PutObject`, `s3:GetObject`, `s3:ListBucket` and multipart-upload actions for the dedicated backup prefix. Do not use long-lived AWS access keys. Enable S3 bucket versioning, block public access, default encryption, and a lifecycle policy (for example, retain daily backups for 30 days and monthly recovery points for 12 months). Apply an S3 Object Lock retention policy if regulatory requirements demand immutable backups.

## Restore and disaster-recovery procedure

1. Select a known-good backup and verify its object metadata and expected size.
2. Restore to a separate, isolated PostgreSQL instance; never test a restore over production.
3. Use `pg_restore --list backup.dump` to inspect the archive.
4. Restore with `pg_restore --clean --if-exists --no-owner --no-acl --dbname="$RESTORE_DATABASE_URL" backup.dump`.
5. Run the API health check, fixture catalogue checks, prediction-ledger integrity endpoint, subscription/payment read checks and admin login verification against the restored environment.
6. Record the restore timestamp, backup object, duration, result and any data-loss window.

A backup is not considered proven until a restore drill succeeds. Perform a restore drill at least quarterly and after material database or schema changes. Keep the restore target isolated and restrict access to production customer data.

## Application monitoring

- API liveness: `GET /health`.
- Admin operations: `GET /v1/admin/operations` (provider ingestion, worker runs and fixture metadata quality).
- Football ledger integrity: `GET /v1/admin/football-integrity` (upcoming fixtures without forecasts, completed forecasts not settled, orphan forecasts and duplicate fixture forecasts).
- Marketing delivery: `GET /v1/admin/marketing/analytics` (outbox queue status and repeated delivery failures).
- Subscription lifecycle and email delivery: inspect the scheduled GitHub Actions runs and their logs.

Configure external uptime monitoring against the deployed API `/health` endpoint and the public web root. Alert on repeated failures, HTTP 5xx responses, stale fixture ingestion, backup workflow failures and a growing marketing email failure queue. The health endpoint is a liveness check; it does not prove database, payment-provider or football-data-provider availability.

## Release and recovery controls

- Keep payment activation disabled until Pesapal sandbox callbacks and subscription transitions are verified.
- Apply SQL migrations in numeric order and record the deployed migration number.
- Deploy API and web services independently; verify their health after each deployment.
- Keep the previous known-good deployment available for rollback.
- Never include database URLs, Supabase service-role keys, payment credentials or backup credentials in logs or committed files.
- Restrict backup access to the smallest possible operator group and periodically review IAM trust and permissions.

## External setup still required

The workflow is committed but cannot create backups until the GitHub secrets/variables, AWS OIDC trust, private S3 bucket and bucket lifecycle policy are configured. A successful workflow run and a successful restore drill are separate release gates.
