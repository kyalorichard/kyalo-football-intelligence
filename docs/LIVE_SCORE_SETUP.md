# KFI live-score integration

Sportmonks live-score ingestion runs inside the **existing KFI API service**.
No additional Render service, worker, database, or hosting component is needed.

## Existing API environment

The existing API service needs:

- `SPORTMONKS_API_TOKEN`: stored as a secret environment variable on the existing API service.
- `DATABASE_URL`: the existing KFI PostgreSQL connection.
- `KFI_LIVE_POLL_SECONDS`: optional; defaults to 60 seconds (minimum 30).

The provider is automatically enabled when the token is present, including when
an older explicit `KFI_DATA_PROVIDERS` value does not yet list Sportmonks.
The token remains server-side and is never exposed to the browser.

## Operation

When the existing API starts, its FastAPI lifespan starts a background polling
task. It fetches Sportmonks' daily livescores feed, normalizes fixture identity,
scores and match state, and persists updates through KFI's existing storage
layer. The task retries after transient failures and stops cleanly when the API
shuts down.

The existing `/v1/fixtures?status=LIVE` endpoint serves persisted live fixtures.
No database schema changes are required.

## Verification

After the development API deploys, inspect its logs for:

- `Sportmonks live-score polling enabled`
- `Sportmonks sync completed: received=... saved_or_merged=...`

If the token is missing, the API logs that polling is disabled. Authentication,
plan access, rate-limit and database errors are logged without printing the token.

Sportmonks only returns competitions enabled on the account. A valid token does
not imply worldwide league coverage; confirm the account's competition access.
