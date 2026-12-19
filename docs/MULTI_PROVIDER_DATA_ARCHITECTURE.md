# KFI Multi-Provider Data Architecture v1.0

## Objective

Decouple fixture/result ingestion from the forecasting engine so KFI can change or combine data suppliers without rewriting models, validation, prediction tracking or dashboard workspaces.

## Current implementation

The default OpenFootball catalogue targets five seasons (the current season and four preceding seasons), using season-specific competition files verified against the upstream repository. The available competition set varies by season; a missing file is recorded as a coverage gap rather than treated as a successful dataset. This is a five-season target for the competitions actually published upstream, not a guarantee of five complete seasons for every competition.

The integration boundary is `src/kfi/providers.py`; ingestion orchestration is in `src/kfi/ingest.py`.

| Adapter | Configuration | Data currently ingested | Important limitation |
|---|---|---|---|
| OpenFootball | Enabled by default; no token | Fixtures and full-time scores in configured JSON datasets | Season/competition coverage varies; fixtures may provide a local kickoff time without a guaranteed timezone; no guaranteed live feed or match statistics |
| football-data.org v4 | `FOOTBALL_DATA_TOKEN` | Fixtures, results, competition and team metadata | Free tier has a restricted competition catalogue and request allowance; verify current plan terms |
| API-Football v3 | Explicit opt-in through `KFI_DATA_PROVIDERS` and `API_FOOTBALL_KEY` | Existing fixtures and available match statistics | Retained for compatibility; not called by default |

Default source selection is `openfootball,football_data`. If no football-data token is configured, that adapter is skipped and OpenFootball remains available. API-Football is deliberately excluded from the default list while the account suspension is being resolved.

## Configuration

Streamlit Secrets or environment variables:

```toml
FOOTBALL_DATA_TOKEN = "your-private-token"
KFI_DATA_PROVIDERS = "openfootball,football_data"
# Optional override: JSON array of raw OpenFootball dataset URLs
# OPENFOOTBALL_DATASETS = '["https://raw.githubusercontent.com/openfootball/football.json/master/2026-27/en.1.json"]'
```

For local development, use the equivalent variables in `.env`. Never commit real tokens.

## Canonical fixture record

Adapters map source payloads into the existing KFI fixture schema and retain provenance:

- `fixture_id`: stable numeric source-scoped identifier compatible with the existing prototype store.
- `source_fixture_id`: provider's native match identifier, where supplied.
- `match_key`: deterministic key derived from date and normalised home/away names; exact matches are reconciled across providers, but this is not a full team-alias resolver.
- `data_source` and `source_url`: provenance.
- `kickoff_precision`: `datetime`, `local_time_timezone_unknown` or `date`; a local time without a known timezone must not be converted to UTC or treated as a verified timestamp.
- Competition, season, team identifiers/names, status, goals and available branding.

Provider-specific team and competition IDs are not interchangeable. Do not join provider IDs across sources without an explicit mapping table.

## Ingestion behaviour

- `sync_date` calls every configured provider and isolates individual source failures.
- If one source fails but another succeeds, successful records are still stored.
- If all configured sources fail, an actionable error is raised.
- `sync_team_history` imports the configured five-season OpenFootball catalogue and a short recent football-data.org result window. API-Football history/statistics remain available only when explicitly enabled.
- Missing corners, cards, lineups, player statistics and scores remain null. They are never converted to zero.
- Storage deduplicates provider-scoped `fixture_id` values and exact `match_key` matches. When sources disagree on kickoff precision, the most precise timestamp is preferred and contributing source names/URLs are retained. Team-name alias resolution remains a data-governance task.

## Scientific and operational safeguards

1. Keep the target kickoff timestamp and its precision. A fixture without a verified UTC kickoff must be treated conservatively in temporal cut-offs.
2. Use only completed matches with valid scores as training outcomes.
3. Preserve source and retrieval timestamps in the next database migration.
4. Validate team aliases and competition identity before combining providers.
5. Compare coverage by competition, season, date and data field before publishing global-coverage claims.
6. Do not infer that a missing statistic equals zero.
7. Verify source licences, attribution requirements, API terms and commercial redistribution rights before monetising derived or displayed data.
8. Cache requests and respect provider rate limits. OpenFootball data is open/public-domain under CC0; its upstream data generation schedule is not the same as a guaranteed live-data SLA.

## Historical catalogue completeness audit

The commercial API endpoint `/v1/coverage` compares the configured OpenFootball dataset URL inventory against source URLs retained on stored fixture records. It reports each configured season/dataset code, stored fixture count, represented/no-record status, and an aggregate representation percentage. The Coverage page renders this audit alongside the observed competition-season matrix.

A dataset with zero stored records is deliberately not labelled as a confirmed upstream 404: it may be missing upstream, empty, unavailable during import, or contain no fixture rows. Provider-run diagnostics remain the source for aggregate missing/download/parse/empty counts. A live catalogue refresh is required before using the representation percentage as an operational acceptance measure.

The API runtime explicitly installs the shared provider HTTP dependency (`requests`) because the expected catalogue inventory is sourced from the shared provider adapter, not a separately maintained duplicate list.



### Season-level completeness and cross-provider reconciliation

The Coverage API now returns a season-level completeness matrix aggregated from the configured OpenFootball dataset inventory. For each season it reports expected datasets, represented datasets, stored fixture rows, latest import outcomes (loaded, missing, empty, download failure, parse failure), and a representation percentage. This is an inventory-coverage measure only: one represented dataset does not prove all fixtures or rounds were imported, and the configured OpenFootball catalogue is not a worldwide universe of competitions.

During fixture merging by canonical `match_key`, KFI retains per-provider reconciliation observations (provider, source identifier/hash, observed status, score and kickoff precision). If completed providers disagree on the score, the selected result continues to follow the existing deterministic precedence rule, but the merged record is marked `score_conflict` and both observed scorelines are retained for review. Agreement across multiple providers is marked `reconciled`; no score conflict is silently discarded. The Coverage API reports multi-source fixture counts, reconciled multi-source counts, score conflicts and the observed conflict rate. Historical rows imported before this feature may not carry reconciliation evidence and should not be interpreted as conflict-free.

No migration is required: reconciliation evidence is additive JSON payload metadata. The API quality query uses existing JSONB payload fields. A staging catalogue refresh is needed before the new matrix and conflict counters can reflect this implementation on stored records.

## Validation

Unit tests cover OpenFootball and football-data.org normalisation, null score handling, stable match keys and provider orchestration. GitHub Actions runs compilation and the full unittest suite on pushes to `main`.

## Next implementation milestones

1. Extend the season catalogue only from upstream-verified files and expose requested, loaded, missing and fixture-row counts by season and competition.
2. Build a team/competition alias registry and cross-provider duplicate reconciliation.
3. Add source refresh timestamps and a provider health panel.
4. Add persistent PostgreSQL storage and scheduled ingestion outside Streamlit Community Cloud.
5. Add licensed live-score, lineup, injury, odds and event-statistics providers only when the product requires them.

### Dataset-level catalogue import outcomes

OpenFootball catalogue runs retain one outcome per requested dataset in the provider-run JSONB telemetry. Outcomes distinguish `loaded`, `missing` (upstream 404), `empty`, `download_failed`, and `parse_failed`, including the season, competition code, source URL, fixture count, and a safe error class where relevant. The Coverage API overlays the latest recorded outcome on the independent stored-provenance count; historical fixture representation and the latest run result are intentionally shown as separate measurements. The telemetry stores complete JSON rather than truncating a serialized JSON string, which could otherwise corrupt the JSON document.


The Coverage API also returns aggregate counts for each latest-run outcome. The Coverage page exposes independent search, season, and outcome filters so operators can isolate missing or failed datasets without affecting the competition inventory filters.


## Provider freshness SLAs and health alerts

The Coverage API resolves a provider-specific freshness threshold from the optional backend-only `KFI_SOURCE_FRESHNESS_SLA_HOURS_JSON` setting. Provider names are normalized to the source-registry keys (for example, `football-data.org` maps to `football_data_org`). When no valid provider-specific threshold is configured, `KFI_PROVIDER_STALE_AFTER_HOURS` is used (default: 36 hours).

Each provider health row now includes:
- `freshness_sla_hours` and `freshness_status` (`fresh`, `stale`, or `unknown`).
- `alert_status`: `critical` for a latest failed run, `warning` for a latest partial run or stale data, `healthy` for a fresh latest successful run, otherwise `unknown`.
- `alert_reasons` with machine-readable causes.

The latest error field now belongs to the latest provider run. An older failure is not shown as the error for a newer successful run. These are visible operational alerts in the Coverage interface; external email/SMS delivery is not claimed by this change.


## Bounded historical recovery planner

Use `python api/scripts/plan_historical_recovery.py` to preview the configured OpenFootball dataset inventory. Optional filters:

```bash
python api/scripts/plan_historical_recovery.py --seasons 2023-24,2024-25 --competitions en.1,de.1 --max-datasets 40
```

The default is preview-only and performs no writes. The planner accepts only HTTPS dataset URLs from the OpenFootball raw GitHub catalogue, deduplicates URLs and caps each plan at 250 datasets. It reports the selected season/competition inventory before execution.

Execution is staging-only and requires all of the following:
- `KFI_ENVIRONMENT=staging`
- `KFI_ALLOW_HISTORICAL_BACKFILL=true`
- `REFRESH_FULL_CATALOGUE=true`
- A staging `DATABASE_URL` (or `SUPABASE_DB_URL`)
- Explicit `--confirm-staging`

Then add `--execute` to the same command. Execution scopes the process to OpenFootball and the selected URLs, then uses the normal fixture validation, provenance attachment and idempotent storage merge path. A truncated plan is never executed. The script does not verify that a database URL is genuinely staging; the operator must confirm the target before setting the staging marker.


## Persistent recovery jobs and resume

Migration `018_historical_recovery_jobs.sql` creates durable recovery campaign and dataset checkpoint tables. Apply migration 018 to the isolated staging database before executing the recovery CLI. Each campaign stores an immutable dataset plan and SHA-256 plan hash; each dataset stores status, attempt count, imported fixture count, timestamps and a bounded error summary. A failed or interrupted campaign can be resumed without reprocessing completed datasets:

```bash
python api/scripts/plan_historical_recovery.py --execute --seasons 2023-24,2024-25 --competitions en.1,de.1 --max-datasets 40 --confirm-staging
python api/scripts/plan_historical_recovery.py --resume-job <JOB-UUID> --confirm-staging
```

Execution still requires `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_HISTORICAL_BACKFILL=true`, `REFRESH_FULL_CATALOGUE=true`, and a staging database URL. The job UUID is printed after the campaign starts. Each dataset is passed separately through the existing `sync_fixture_catalog` ingestion path; fixture validation, provenance attachment and idempotent upserts are not duplicated. Resume verifies the stored plan hash and checkpoint count before continuing. The CLI cannot independently prove that a supplied database URL targets staging; the operator must verify the target and apply migration 018 first.
\n\n## Versioned pre-match feature snapshots\n\nThe shared package exposes `kfi.feature_store.build_fixture_feature_snapshot(fixture, history)` and `persist_feature_snapshot(conn, snapshot)`. The first feature set is `kfi_match_context` version `1.0.0`; it stores competition-scoped completed-match counts, recent form, goals-for/against averages, Elo ratings and source references. It reuses the model layer's kickoff-precision-aware `prior_fixture_mask`, excludes unfinished records and uses the existing `kfi_feature_snapshots` table from migration 016. Snapshot hashes are deterministic for identical feature inputs and persistence is idempotent. This is an initial pre-match feature contract, not yet a full feature registry, online serving store, or production model promotion.\n\n
The staging-only batch writer is `api/scripts/build_feature_snapshots.py`. It reads the shared fixture store, refuses to proceed if the database read silently fell back to CSV, and writes snapshots in the existing database contract. It requires `KFI_ENVIRONMENT=staging`, `KFI_ALLOW_FEATURE_SNAPSHOT_WRITES=true`, a verified staging `DATABASE_URL`, and `--confirm-staging`. Example: `python api/scripts/build_feature_snapshots.py --limit 500 --confirm-staging`. The limit is bounded to 5,000 fixtures per run; identical snapshots are idempotent. No production write is authorized by this script.


### Structured outcomes in resumable recovery campaigns

Recovery now consumes the exact per-dataset outcome emitted by the OpenFootball adapter instead of treating every non-throwing import as a successful dataset. Checkpoints distinguish loaded, missing, empty, download-failed and parse-failed outcomes. Missing and empty datasets are terminal coverage gaps; download and parse failures remain retryable on resume. The campaign continues across the selected inventory so one failing competition does not prevent later datasets from being assessed. Migration 019 extends the checkpoint status constraint; apply it to staging before using the updated recovery CLI. A dataset with no matching or ambiguous provider outcome is marked failed rather than guessed.


### Administrator score-conflict review

The operations administrator's existing identity-review panel now includes a read-only queue of merged fixtures marked `score_conflict`. It exposes fixture identity, conflicting score observations and a redacted evidence subset (provider, source identifier/hash, status, score and kickoff precision). Raw source URLs and raw provider payloads are not returned. The queue is limited to 40 recent samples and does not adjudicate or overwrite results; corrections remain a separately audited manual governance action.


### Governed result adjudication (migration 020)

Operations administrators can record a manual result decision only for a fixture currently flagged `score_conflict`. The decision requires a result status, bounded non-negative score and documented rationale. The service snapshots a redacted set of provider observations (provider, source identifier/hash, status, score, date and kickoff precision), writes an append-only row to `kfi_fixture_adjudications`, and records the action in `kfi_admin_audit_log`. It does not rewrite `kfi_fixtures`, prediction-ledger outcomes, or historical evaluation data. A current decision can be withdrawn only with a documented reason; withdrawal retains the original decision and permits a replacement. A partial unique index allows at most one current adjudication per fixture. Apply migration 020 before enabling the administrator controls.
