# Scientific methods and validation protocol

## Forecasting target and information set
For each fixture, define the target as the full-time home/draw/away result and scoreline. Features must be restricted to information timestamped before the scheduled kickoff. Completed fixtures are selected by kickoff timestamp and competition. Post-match statistics, final lineups and updated injury reports must never leak into a pre-match prediction.

## Goal model: time-decayed team strengths and Elo
The goal baseline estimates competition-level home and away scoring rates and shrinks team attack/concession rates toward the competition baseline. Match observations receive exponential recency weights with a configurable 365-day half-life. This allows recent performance to contribute more than older results while retaining shrinkage for sparse team samples.

A chronological Elo rating is calculated from completed same-sample matches. Ratings start at 1500, use a K-factor of 20 and a 60-point home-advantage term when calculating expected results. A conservative Elo adjustment modifies the two goal intensities symmetrically; it is intentionally modest and is a modelling heuristic to be evaluated, not a proven improvement. The resulting scoreline distribution remains an independent Poisson model.

## Elo update
For each historical match, expected home score is:
P(H) = 1 / (1 + 10^(-(R_home + HFA - R_away)/400)).
The observed score is 1 for a home win, 0.5 for a draw and 0 for an away win. Ratings are updated by K times the observed-minus-expected score. Matches are processed in chronological order.

## Count outcomes
Corners and card counts are aggregated by fixture. A Poisson distribution is used when sample variance is close to or below the mean; otherwise a moment-matched Negative Binomial distribution is used. The current implementation requires at least 20 observed fixtures and uses pooled observations. This is an exploratory baseline only.

## Validation
The dashboard provides an expanding-window chronological evaluation within each competition. Each test fixture is forecast only from earlier completed fixtures. Report multiclass Brier score, log loss and accuracy. Lower Brier and log loss indicate better probabilistic performance. Accuracy is not a proper scoring rule and must not be used alone. The Elo and recency parameters are provisional defaults and must be compared against the previous baseline on identical rolling-origin folds before being promoted as superior.

## Required next scientific milestones
1. Compare Elo/time-decay against the independent Poisson baseline on identical walk-forward folds.
2. Implement Dixon–Coles low-score dependence and test its incremental value.
3. Add feature-rich count models for corners and cards.
4. Add rolling-origin validation across seasons and competitions.
5. Calibrate probabilities using training/validation splits only.
6. Report reliability diagrams, confidence intervals and sample sizes.
7. Compare against league base rates and market-implied baselines.
8. Register model version, feature version, training window and prediction timestamp for every forecast.
9. Monitor calibration drift and data coverage before retraining.

No model guarantees a match outcome. Do not label model probabilities as certainty or as a guaranteed betting edge.
