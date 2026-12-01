# Final development model card

Status: final development refit completed and functionally verified. The reserved FY2025 test remains unscored. These models were fitted using only information before 1 May 2024.

## Frozen roles

- Next hour: additive ETS with weekly seasonality (672 quarter-hour steps) and damped additive trend. The variant was chosen by the declared February-April 2024 development-selection procedure. Smoothing parameters are fitted per station on its latest clean 2-8 weeks, with states initialized from available clean history at forecast time.
- Next day and week, primary curve forecast: normal-training Extra Trees.
- Next day and week, peak-emphasis alternative: Extra Trees with high-demand relative training weight 4, normalized to mean one within each station.

Both tree roles use 160 trees, depth 18, minimum leaf size 4, max_features=.85, one worker, and random seed 42 + horizon length. A model uses 19,995 station-balanced point examples, 645 per station, drawn from the whole available development period. The ordinary and weighted roles share the same examples for each horizon. This retains the evaluated sample budget rather than fitting every possible quarter-hour/lead pair.

There are four shared tree model files and one hourly ETS parameter file containing 31 station fits. The data include 31 corrected station identities, including Strathfield South 132/11 kV and Waverley 132/11 kV. Four additional explicitly selected identities are required to reach 35.

## Selection versus final accuracy

Hourly ETS selection: 18 calendar issue times, 360 eligible station curves of 558 planned, 64.52% coverage and at least 10 curves per station. The chosen selection MAE is 0.217813 MW. This number chose a setting on development data; it is not the accuracy of the final model on an independent test.

Previous chronological experiments supply the development evidence for the candidate roles. The new endpoint curves are unscored demonstrations. A source-corrected FY2025 evaluation is still required. Primary and peak-emphasis roles are locked before viewing those results; choosing a new winner after the final test would require separate validation.

## Inputs and preprocessing

Canonical input: canonical_data_v3/prepared_data_cache.npz. Quality labels: quality_policy_v3/quality_registry.npz. Publisher local dates and the ordered 15-minute grid are retained without UTC/daylight-saving conversion. The cached period is 1 May 2019 00:15 to 30 April 2024 23:45.

Historical carry-forward is limited to four readings. Long gaps and quarantined repeats remain unavailable. Future actual demand is not needed to issue a forecast. Each station needs a measured current reading and a full usable week of past inputs. Real zero and negative observations and predictions are retained. No source peak is clipped or removed because it is hard to predict.

Tree targets and demand-history features use station medians calculated from trusted pre-cutoff observations. Peak training labels use that station's pre-cutoff 90th percentile. Future demand never enters the features. Only known future calendar fields are used beyond the issue time. Input feature names and station order are stored with each model.

## Demonstration output

Issue: 30 April 2024 23:45, the development endpoint. Forecasts start 1 May 2024 00:00. The next hour contains 4 points through 00:45; the next day contains 96 points through 1 May 23:45; the week contains 672 points through 7 May 23:45. All 31 stations are history-eligible at this endpoint.

Primary and peak-emphasis day/week curves are separate point forecasts. They can cross; the peak-emphasis curve is not a guaranteed upper bound or prediction interval. CSV values are MW. Forecast peak summaries describe predicted peaks only. There are no measured future targets or accuracy metrics in the demonstration.

The current inference adapter intentionally supports this endpoint only. It rejects earlier issue dates to avoid using parameters fitted with later observations in a backtest. Rolling FY2025 evaluation needs an adapter using newly available history prefixes with frozen training scales; it must not reuse this endpoint adapter as a historical scorer.

## Limits

Repeated-profile status and exceptional published source peaks remain unconfirmed. Their treatment remains a retrospective sensitivity assumption. Long gaps limit earlier evaluation coverage. The final refit does not remove those limitations or establish performance during telemetry outages. The forecast dates are historical May 2024 demonstrations, not a live 2026 feed. No operating tolerance, equipment-capacity assessment or calibrated risk guarantee is provided by the study.

## Functional verification

Eleven new tests passed. Verification checks 39,990 training rows in two horizon-specific index sets, all training references, 62 station-weight sums, four tree-model reloads, all 47,616 tree forecast values, 155 ETS fit records, 31 endpoint ETS reference forecasts, five CSVs and all 47,740 forecast values. These are software/data checks, not a new accuracy estimate.

Use the pinned packages in requirements-final-runtime.txt. The observed runtime is Python 3.12.14. Full earlier experiments retain their own broader requirements lock. Models and metadata hashes are recorded in manifest.json and specification.json.
