# KFI canonical football identity and reconciliation

## Purpose

KFI ingests the same fixture from multiple providers. Provider-specific fixture IDs are not globally interchangeable, and club or competition labels can differ. The identity layer creates deterministic cross-provider keys while preserving source IDs and original display labels.

## Identity contract (`kfi-identity-v1`)

- Team keys use Unicode-normalized, case-folded names and a small reviewed alias dictionary. Team IDs are deterministic hashes of those canonical keys.
- Competition keys use normalized competition names, reviewed aliases and removal of trailing season labels (for example, `2026/27`). Country remains metadata rather than part of the key so feeds with missing country can reconcile.
- Fixture match keys combine calendar date, competition identity, canonical home-team key and canonical away-team key.
- Provider-specific IDs remain in `source_fixture_id`, `source_home_id`, `source_away_id` and `source_league_id`.
- Original team and competition display labels remain unchanged for presentation.
- No fuzzy matching is used for primary identity. Similarity-based suggestions must be reviewed before becoming an alias.

## Reconciliation safeguards

- Competition is part of fixture identity, so same-day fixtures between the same named sides in different competitions remain separate.
- Alias mappings are explicit and versioned in code.
- Existing completed scores are not replaced by an unplayed provider response.
- Kickoff precision and provider provenance are retained.
- The storage layer upgrades legacy date/team keys in memory during fixture refresh and queries legacy keys (including known alias spellings) before replacing records. It writes the canonical key on the next successful refresh; no standalone database migration or bulk data rewrite is triggered.
- PostgreSQL replacement is limited to the exact record keys selected for reconciliation, avoiding broad deletes by legacy match key.

## Alias governance

Add an alias only when two labels are known to refer to the same club or competition. Do not add short nicknames or ambiguous abbreviations. Before adding an alias, test provider variants resolve to the same identity, unrelated names remain distinct, fixture identity remains competition-scoped, and source IDs/display labels remain available.

## Operational limitations

The current alias set is intentionally conservative and not a global football entity master. Promoted/relegated teams, reserve sides, women's teams, youth teams and clubs sharing names require careful disambiguation. Country is retained as metadata but not included in the competition identity key, allowing a source that omits country to reconcile with one that supplies it. Competition name therefore remains the primary competition namespace; same-named competitions across countries require a future curated competition-ID registry. Canonical team IDs remain stable for unchanged canonical labels; an alias that changes a team's canonical key can change its generated ID, so saved-team/watchlist references need an explicit compatibility mapping before expanding the alias set.

## Acceptance

Automated tests cover reviewed alias equivalence, competition separation, cross-provider key stability and legacy-key upgrade. Live multi-provider reconciliation still requires a staging database refresh and comparison of duplicate counts before production use.
