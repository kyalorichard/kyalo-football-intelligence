# KFI live-score ingestion

KFI uses Sportmonks v3 for live fixture updates. The token is read only by the
backend and must never be exposed to the browser.

## Required environment

Configure these variables on the Render service that runs the live worker:

- `SPORTMONKS_API_TOKEN`: token created in MySportmonks.
- `DATABASE_URL`: the same PostgreSQL connection string used by the existing
  KFI API service. Do not create another database.
- `KFI_LIVE_POLL_SECONDS`: optional polling interval; defaults to 60 seconds.
- `KFI_DATA_PROVIDERS`: optional provider list. The default now includes
  `sportmonks`; if this variable is already explicitly set, include
  `sportmonks` in its comma-separated value.

## Render worker

Create a **Background Worker** for this repository and branch. Use:

- Build command: `pip install -r requirements.txt`
- Start command: `PYTHONPATH=src python -m kfi.live_sync`

Copy the existing API's database environment variable into the worker's
environment (prefer a shared Render Environment Group). Add the Sportmonks
token as a secret environment variable. Do not put the token in source code,
GitHub, frontend variables, or chat.

The worker polls the Sportmonks daily livescores feed, including participants,
scores, state, periods and events. It writes through KFI's existing fixture
storage layer and canonical match key. This feed includes scheduled, in-play
and recently completed matches, so the backend can transition a match out of
LIVE when Sportmonks reports a terminal state.

## Manual smoke test

Run once from the repository root:

```bash
PYTHONPATH=src python -m kfi.live_sync --once
```

A successful run logs the number of fixtures received and saved/merged. A
match-free period is a valid zero-fixture result. Provider authentication,
plan access, rate-limit and database errors are logged without printing the
token.

## Scope and coverage

The adapter only returns competitions enabled on the Sportmonks account.
A valid token does not imply worldwide league coverage. The free account
currently has a limited competition selection; confirm enabled leagues in
MySportmonks before treating the feed as global coverage.
