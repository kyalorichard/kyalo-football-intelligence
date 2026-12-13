# Scientific methods and validation protocol

## Forecasting target and information set
For each fixture, define the target as the full-time home/draw/away result and scoreline. Features must be restricted to information timestamped before the scheduled kickoff. Completed fixtures are selected by kickoff timestamp and competition. Post-match statistics, final lineups and updated injury reports must never leak into a pre-match prediction.

## Goal baseline
The current model estimates home and away expected goals using competition-level home/away scoring means and shrunk team scoring/conceding rates. Independent Poisson score probabilities are formed as P(H=i,A=j)=Pois(i;lambda_H)*Pois(j;lambda_A), normalised over the score grid. Market probabilities are sums over the corresponding scoreline events.

## Count outcomes
Corners and card counts are aggregated by fixture. A Poisson distribution is used when sample variance is close to or below the mean; otherwise a moment-matched Negative Binomial distribution is used. The current implementation requires at least 20 observed fixtures and uses pooled observations. This is an exploratory baseline only. Future releases should estimate team- and competition-specific rates with overdispersion and temporal decay.

## Validation
The dashboard provides an expanding-window chronological evaluation within each competition. Each test fixture is forecast only from earlier completed fixtures. Report multiclass Brier score, log loss and accuracy. Lower Brier and log loss indicate better probabilistic performance. Accuracy is not a proper scoring rule and must not be used alone.

## Required next scientific milestones
1. Add timestamped raw data and source provenance.
2. Implement time-decayed team ratings and Elo.
3. Implement Dixon–Coles low-score dependence.
4. Add feature-rich count models for corners and cards.
5. Add rolling-origin validation across seasons and competitions.
6. Calibrate probabilities using training/validation splits only.
7. Report reliability diagrams, confidence intervals and sample sizes.
8. Compare against league base rates and market-implied baselines.
9. Register model version, feature version, training window and prediction timestamp for every forecast.
10. Monitor calibration drift and data coverage before retraining.

No model guarantees a match outcome. Do not label model probabilities as certainty or as a guaranteed betting edge.
