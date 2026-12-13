# KFI Expanded Prediction Markets

## Release identifier

The expanded market fields use model version `kfi-markets-v2-provisional`. This is a new immutable prediction version so the scheduled pipeline can generate new records without overwriting historical forecasts from `kfi-goals-v1-provisional`.

## Goal markets

The scoreline probability matrix supplies:

- Over/Under 0.5, 1.5, 2.5, 3.5, 4.5 and 5.5 total goals.
- 1X2 and double-chance outcomes.
- BTTS Yes/No.
- A structured top-five correct-score candidate list, with home goals, away goals and model probability for each scoreline.

The over/under probabilities are derived from the same normalized score matrix. Complementary over/under lines should sum to one, subject only to floating-point precision.

## Corners and cards

When at least 20 historical fixture-level observations are available in the supplied statistics history, KFI fits a Poisson count model or a negative-binomial count model based on observed dispersion.

Current markets include:
- Total corners Over 7.5, 8.5, 9.5, 10.5 and 11.5, plus selected unders.
- Yellow cards Over 1.5, 2.5, 3.5, 4.5 and 5.5, plus selected unders.
- Red cards Over 0.5 and 1.5.

If the source statistics are absent or the observation threshold is not met, these markets remain null and are not displayed as forecasts. The observation threshold is a minimum engineering guardrail, not evidence that the market model is calibrated or predictive.

## Storage and delivery

The pipeline writes the expanded fields to the immutable prediction ledger with the new model version. The subscriber prediction API returns the full stored record. The premium UI renders market lines only when a numeric probability is present.

## Validation and limitations

- Goal-market probabilities are internally coherent with the model's score matrix.
- Correct-score candidates are ranked from the same score matrix.
- Corners/cards use a fitted count distribution and are provisional.
- No probability calibration has been enabled for these new markets.
- Historical evaluation must be market-specific. Do not reuse 1X2 accuracy as evidence for corners, cards or correct-score performance.
- Data coverage and sample size vary by competition and provider. Sparse or missing statistics are shown as unavailable.
- Predictions are statistical estimates and are not guarantees or betting recommendations.
