# KFI Customer Experience and Fixture Discovery

## Customer-facing routes

- `/`: public product landing page.
- `/login` and `/signup`: Supabase customer authentication.
- `/dashboard`: authenticated customer workspace with membership details, catalogue metrics and upcoming fixtures.
- `/fixtures`: public fixture discovery with team, country, competition, status and date filters.
- `/predictions`: public prediction feed with basic 1X2, goals and BTTS filters.
- `/matches/[fixtureId]`: match centre with public forecast summary and subscriber-only advanced analysis when an active session is present.
- `/premium/predictions`: authenticated subscriber prediction centre with 1X2, goals, BTTS, double chance, correct-score, corners and cards filters.
- `/performance`: historical performance metrics calculated only from reconciled forecast outcomes.
- `/account`: authenticated membership status.
- `/subscribe`: membership plan selection. Checkout remains disabled until the merchant configuration and payment test gates are complete.

## Fixture API

### `GET /v1/fixtures`

Supported query parameters:

| Parameter | Meaning |
|---|---|
| `days` | Default forward window when explicit dates are omitted (1–365). |
| `date_from`, `date_to` | Inclusive ISO calendar dates. |
| `competition` | Partial, case-insensitive competition match. |
| `country` | Partial, case-insensitive country match. |
| `status` | Exact normalized status (for example NS, LIVE, FT, PST). |
| `q` | Partial, case-insensitive home or away team match. |
| `limit`, `offset` | Bounded pagination controls. |

The API returns the matching fixture records, total match count and applied date window. Query values are parameterized; no client-supplied SQL is accepted.

### `GET /v1/competitions`

Returns the competition and country facets represented in the current fixture catalogue. Facets are data-driven: a competition or country is not displayed as covered unless it is present in stored records.

### `GET /v1/matches/{fixture_id}`

Returns the stored fixture and a restricted public forecast summary.

### `GET /v1/premium/matches/{fixture_id}`

Requires a valid Supabase bearer token and active subscription; returns detailed model output for the selected fixture.

### `GET /v1/premium/predictions`

Requires a valid Supabase bearer token and active subscription; returns the detailed forecast ledger for subscriber market filtering.

### `GET /v1/performance`

Summarises only reconciled forecasts with completed outcomes. Empty evaluation samples are returned as unavailable rather than displaying invented accuracy.

### `GET /v1/overview`

Returns catalogue-wide counts for stored fixtures, upcoming fixtures, live fixtures, represented competitions and published predictions. These are operational catalogue counts, not claims of complete global coverage.

## Data and coverage rules

1. The existing KFI ingestion and PostgreSQL fixture ledger remain the source of truth.
2. The commercial API reads stored records; it does not start provider scraping or model training during customer page requests.
3. OpenFootball coverage is limited to the published competitions/seasons configured in the existing ingestion module. Optional provider coverage depends on credentials, plan limits and provider availability.
4. A blank country field remains blank. KFI must not infer a country from a competition name.
5. A missing kickoff time is displayed as unavailable; date-only sources must not be presented as precise kickoff times.
6. Empty catalogues and API failures must be shown as clear empty/error states, never as fabricated fixtures.
7. Forecasts are estimates and must not be described as guaranteed outcomes.

## Authentication and payment boundary

The customer dashboard and premium prediction routes require a valid Supabase session. Premium forecast endpoints additionally require an active subscription. Public fixture and overview endpoints remain read-only catalogue endpoints. Payment initiation is controlled independently by the server-side `PAYMENTS_ENABLED` flag, which defaults to false. No browser redirect can activate a membership; provider confirmation remains a server-side requirement.


## Match Centre historical context and probability diagnostics

The Match Centre reports current-season (when a season label exists) form, venue splits and standings from completed fixtures available before kickoff. Head-to-head results are separately expanded across all prior seasons in the same competition, also excluding fixtures that are not strictly prior to the target kickoff. The interface displays the scope and number of prior meetings so users can distinguish current-season form from longer-run matchup history.

The public forecast snapshot may include normalized 1X2 probability entropy, maximum outcome probability and the gap between the top two outcomes. These describe probability-distribution dispersion only. They are not calibrated confidence scores, confidence intervals or guarantees of correctness.
