# Scientific methods and validation protocol

## Forecasting target and information set
For each fixture, define the target as the full-time home/draw/away result and scoreline. Features must be restricted to information timestamped before scheduled kickoff. Completed fixtures are selected by kickoff timestamp and competition. Post-match statistics, final lineups and updated injury reports must never leak into a pre-match prediction.

## Goal model: time-decayed team strengths and Elo
The goal baseline estimates competition-level home and away scoring rates and shrinks team attack/concession rates toward the competition baseline. Match observations receive exponential recency weights with a provisional 365-day half-life.

A chronological Elo rating is calculated from completed matches in the supplied training sample. Ratings start at 1500, use a K-factor of 20 and a 60-point home-advantage term. A conservative Elo adjustment modifies expected-goal intensities. These are provisional hyperparameters, not evidence of improved forecast performance.

## Dixon-Coles low-score dependence
The independent Poisson score matrix is adjusted for dependence in the four low-score outcomes (0-0, 0-1, 1-0 and 1-1). With home and away expected goals lambda_H and lambda_A and dependence parameter rho, the correction factors are:
- 0-0: 1 - lambda_H * lambda_A * rho
- 0-1: 1 + lambda_H * rho
- 1-0: 1 + lambda_A * rho
- 1-1: 1 - rho

The corrected score matrix is renormalised before market probabilities are calculated. The current rho default is -0.05 and is clipped to a conservative interval [-0.10, 0.10] to avoid invalid probabilities. This is a provisional fixed parameter, not an estimate fitted from the user's data. It must be estimated or tuned using training data only, then evaluated on later untouched matches. The correction affects low scorelines and consequently can change 1X2, totals, BTTS and correct-score probabilities.

## Count outcomes
Corners and card counts are aggregated by fixture. A Poisson distribution is used when sample variance is close to or below the mean; otherwise a moment-matched Negative Binomial distribution is used. The current implementation requires at least 20 observed fixtures and uses pooled observations. This is an exploratory baseline only.

## Validation
The dashboard provides an expanding-window chronological evaluation within each competition. Each test fixture is forecast only from earlier completed fixtures. Report multiclass Brier score, log loss and accuracy. Lower Brier and log loss indicate better probabilistic performance. Accuracy is not a proper scoring rule and must not be used alone.

The Elo, time-decay and Dixon-Coles parameters are provisional defaults. Compare the independent Poisson, Elo/time-decay and Dixon-Coles variants on identical rolling-origin folds before promoting a model as superior. Probability calibration must be fitted on training/validation data only and evaluated on a later untouched test period.

## Required next scientific milestones
1. Compare model variants on identical chronological folds and retain a reproducible benchmark.
2. Estimate Dixon-Coles rho using training data only and test parameter stability across competitions.
3. Add rolling-origin validation across seasons and competitions.
4. Calibrate probabilities using training/validation splits only.
5. Report reliability diagrams, confidence intervals and sample sizes.
6. Compare against league base rates and market-implied baselines.
7. Register model version, feature version, training window and prediction timestamp for every forecast.
8. Monitor calibration drift and data coverage before retraining.

No model guarantees a match outcome. Do not label model probabilities as certainty or as a guaranteed betting edge. The current production forecast version is `kfi-poisson-elo-dc-v1`; it remains an uncalibrated research baseline until independent chronological holdout evidence supports a formal release.


## Performance history persistence
Each completed model-comparison run can append model/fixture probability records to a local CSV history, deduplicated by model, fixture and date. The app exposes the stored records for inspection and export. This local file is not durable on Streamlit Community Cloud, where the app filesystem may be recreated; production use requires managed persistent storage such as PostgreSQL.


## Team strength diagnostics
The Competition & Team Intelligence workspace includes chronological Elo ratings and recency-weighted team scoring/concession estimates. Goal-rate estimates use a Gamma-Poisson-style league prior to shrink small-sample estimates toward the selected competition baseline. Attack and defensive indices are expressed relative to that baseline (100 = average); the composite strength index is the geometric mean of the two indices.

Elo uses a provisional 1500 initial rating, K-factor 20 and 60-point home-advantage term. Recency half-life and prior strength are user-adjustable diagnostics. Approximate 95% intervals use a normal approximation around the shrunk rate and are not calibrated forecast intervals. These indicators use completed scorelines only; they do not incorporate xG, shots, possession, line-ups, injuries or odds. Validate any use as a forecast feature with chronological out-of-sample tests before production deployment.


## Team-strength feature ablation in forecasting
The walk-forward model comparison now includes a fourth variant, "Elo + stronger team-strength shrinkage". It uses the same chronological fixtures and training cutoffs as the existing three variants, but increases the attack/defence shrinkage prior strength from 5 to 10 effective prior matches. This is an ablation of the strength prior, not a separately learned model and not a claim that the team-strength dashboard composite is already a validated forecast feature.

All variants are evaluated using multiclass Brier score, log loss and accuracy on identical test fixtures. Lower Brier and log loss are preferred; accuracy is secondary. The additional variant must not be promoted to the default forecasting configuration unless it improves proper scoring rules on sufficiently large, independent chronological test data and remains stable across competitions and seasons.
