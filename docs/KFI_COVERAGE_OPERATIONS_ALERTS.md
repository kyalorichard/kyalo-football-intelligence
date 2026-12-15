# KFI Coverage Operations Alerts

## What the worker does

`api/scripts/coverage_alert_worker.py` converts the existing `/v1/coverage` telemetry into durable operations alerts:

- Provider failures are critical.
- Provider partial runs and stale provider data are warnings.
- Historical dataset download/parse failures are critical.
- Missing, empty, or unrepresented configured historical datasets are warnings.
- A healthy subsequent coverage snapshot resolves an active alert and queues a recovery notification.

Recipients are active `super_admin` and `operations_admin` accounts only. In-app notices use the existing `kfi_notifications` table. Email is queued only where the administrator has explicitly enabled email in `kfi_user_alert_preferences`; the existing email outbox worker remains responsible for delivery. The worker does not send email directly.

Alert fingerprints suppress repeat notifications for an unchanged issue. A changed issue creates a new notification; a resolved issue creates a recovery notice. A PostgreSQL advisory lock prevents overlapping worker runs.

## Local setup

1. Apply `database/migrations/026_coverage_operations_alerts.sql` to a local KFI database after migrations 001-025.
2. Ensure at least one test administrator exists in `kfi_admin_users` with role `operations_admin` or `super_admin` and status `active`.
3. Optionally set that administrator's `kfi_user_alert_preferences.email_enabled = TRUE` to queue email as well as in-app alerts.
4. Run the worker against the local database:

```bash
KFI_ENVIRONMENT=local DATABASE_URL="$KFI_LOCAL_DATABASE_URL" \
  PYTHONPATH=api python api/scripts/coverage_alert_worker.py
```

5. Run the focused regression tests from the repository root:

```bash
PYTHONPATH=api pytest -q api/tests/test_coverage.py api/tests/test_coverage_alert_worker.py
```

6. Re-run without changing the underlying issue to verify deduplication. Then resolve the source condition and run again to verify the recovery notice. Reintroduce the same issue after recovery to confirm a new alert episode is created.

## Staging workflow

The manual GitHub Actions workflow `.github/workflows/coverage-ops-alerts.yml` uses only `KFI_STAGING_DATABASE_URL`. It is deliberately manual and does not use the scheduled production `DATABASE_URL` secret. Run it only after local validation and staging migration application.

Do not schedule this worker against production until staging behaviour, recipient configuration, and email delivery have been explicitly accepted.
