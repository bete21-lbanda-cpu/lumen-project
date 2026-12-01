# LUMEN final model selection assessment
Status: **Proposals for approval**. This package is an engineering assessment; dashboard integration is a separate action.

## Evidence and scope
The AI and statistical workspaces contain all fitted families. The individual comparison contains the standardised single-thread CPU benchmark, paired tests and exploratory decision matrix. The bottom-up aggregate experiment is **complete**. Its aggregate array hash and verification record were checked; its separate Monday example is excluded here. The aggregate is the combined recorded demand of the **fixed 31 selected Ausgrid substations**. The available evidence cannot establish a non-overlapping electrical boundary or full-network demand.

| horizon | origins | possible_points | eligible_actuals | shared_points | shared_complete_curves |
| --- | --- | --- | --- | --- | --- |
| 4.000 | 366.000 | 1,464.000 | 1,416.000 | 1,354.000 | 334.000 |
| 96.000 | 365.000 | 35,040.000 | 34,017.000 | 32,358.000 | 215.000 |
| 672.000 | 359.000 | 241,248.000 | 234,391.000 | 221,614.000 | 94.000 |

Individual point errors use the ten-family common observed mask. Individual baseline improvements are labelled as a separate matched-baseline panel. Aggregate primary results require all 31 actuals and all 13 forecasts at each issue and lead. Missing observations never become zero. Forecast coverage is shown both before and after the common-mask intersection. Full tables cover all ten families and, for the aggregate, the three baselines. Forecast ranks and weight-scenario scores are retrospective.

## Six proposed assignments
| forecasting_task | primary_model | alternative_model | lowest_mae_model | primary_mae_mw | alternative_mae_mw |
| --- | --- | --- | --- | --- | --- |
| Individual next hour | SARIMAX | ETS | SARIMAX | 0.656 | 0.780 |
| Individual next day | XGBoost | Random Forest | Random Forest | 1.601 | 1.580 |
| Individual next week | XGBoost | Extra Trees | Extra Trees | 1.997 | 1.954 |
| Aggregate next hour | SARIMAX | ETS | SARIMAX | 12.520 | 13.477 |
| Aggregate next day | XGBoost | Random Forest | XGBoost | 37.905 | 38.399 |
| Aggregate next week | XGBoost | Extra Trees | Extra Trees | 50.473 | 50.235 |

The provisional individual assignments remain technically justified, subject to fresh validation. The lowest-error individual day model was Random Forest and the lowest-error week model was Extra Trees. Choosing XGBoost for those two horizons reflects the small observed point-error trade-off, its weekly peak magnitude results and compact footprint, and a single implementation for both views. It is not an accuracy-first choice for every horizon. A peak-first weekly objective would require further evidence and a separate review of alternatives.

- **Next hour.** Individual SARIMAX minus ETS: Δ MAE -0.123 MW; 95% interval [-0.153, -0.093]; Holm p=0.0135. Development MAE 1.286 vs 0.671 MW. Conditional weight-scenario first places: SARIMAX 7. Aggregate: Δ MAE -0.957 MW; 95% interval [-2.044, 0.165]; Holm p=1. Peak magnitude MAE 12.588 vs 13.754 MW, timing MAE 0.13 vs 0.16 h.
- **Next day.** Individual XGBoost minus Random Forest: Δ MAE +0.022 MW; 95% interval [-0.004, 0.046]; Holm p=1. Development MAE 1.655 vs 1.623 MW. Conditional weight-scenario first places: XGBoost 7. Aggregate: Δ MAE -0.494 MW; 95% interval [-1.500, 0.488]; Holm p=1. Peak magnitude MAE 53.522 vs 56.685 MW, timing MAE 1.88 vs 1.86 h.
- **Next week.** Individual XGBoost minus Extra Trees: Δ MAE +0.043 MW; 95% interval [0.008, 0.077]; Holm p=0.3687. Development MAE 1.995 vs 1.983 MW. Conditional weight-scenario first places: XGBoost 7. Aggregate: Δ MAE +0.237 MW; 95% interval [-1.127, 1.575]; Holm p=1. Peak magnitude MAE 132.645 vs 150.284 MW, timing MAE 55.09 vs 56.06 h.

Individual uncertainty is reused from the study's 14-issue moving-block analysis with its original Holm correction. Aggregate uncertainty is calculated separately on the 13-member complete-aggregate mask. It uses 19,999 whole-issue moving-block resamples with 14 issues primary and 7/28 as sensitivity. Holm adjustment covers 78 pairs × three horizons per block setting. Intervals are pointwise; absence of adjusted significance is not equivalence. Forecast overlaps and a single fiscal year limit generalisability. Development origins are sparse and differently distributed, with June hour/day actuals unavailable. The performance reversal for hourly SARIMAX versus ETS deserves a fresh holdout check.

## Aggregate support and performance
| horizon_steps | model | mae_mw | rmse_mw | wape_pct | mape_pct | mase | nrmse_pct | bias_mw | peak_magnitude_mae_mw | peak_timing_mae_hours | forecast_coverage_pct | common_scoring_coverage_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4.000 | sarimax | 12.520 | 18.578 | 2.103 | 2.125 | 0.279 | 3.081 | 0.345 | 12.588 | 0.126 | 100.000 | 95.621 |
| 96.000 | xgboost | 37.905 | 58.039 | 6.377 | 6.293 | 0.846 | 9.627 | 1.045 | 53.522 | 1.885 | 100.000 | 95.123 |
| 672.000 | xgboost | 50.473 | 74.261 | 8.486 | 8.360 | 1.126 | 12.317 | 1.467 | 132.645 | 55.088 | 100.000 | 94.549 |

The baseline columns below are relative MAE improvement percentages calculated on identical aggregate support. Cancellation is the percentage reduction from the sum of station absolute errors to the absolute error of the total.

| horizon_steps | persistence_mae_improvement_pct | daily_naive_mae_improvement_pct | weekly_naive_mae_improvement_pct | cancelled_station_absolute_error_pct | peak_underprediction_pct |
| --- | --- | --- | --- | --- | --- |
| 4.000 | 48.112 | 73.602 | 81.805 | 38.099 | 43.413 |
| 96.000 | 69.165 | 19.075 | 40.225 | 21.901 | 57.209 |
| 672.000 | 61.741 | 23.669 | 20.997 | 17.676 | 78.723 |

Aggregated errors can offset and still leave large common shocks. Aggregate WAPE and station-pooled WAPE use the same matched rows and their corresponding absolute-demand denominators; cancellation has no demand denominator. Sign, over/underprediction frequency and pairwise station correlation are in the full aggregate evidence. Aggregate MASE and NRMSE use complete, quality-accepted aggregate development history. Peaks use the maxima of the summed curves and only complete matched paths. Weekly peak results are based on 94 complete curves. XGBoost still underpredicts most peaks and has timing MAE around two days. The weekly seasonal baseline had lower peak magnitude MAE (113.01 MW), even though its overall curve MAE was higher (63.89 MW). The weekly assignment is for planning curves. Precise weekly peak timing and capacity alerts require separate validation.

## Operational readiness
The verified capabilities and proposed operations are distinct in the suitability CSV and JSON. SARIMAX and ETS use station-specific state; supply every post-state quarter-hour interval and restart from a compatible saved checkpoint. The verified SARIMAX candidate is a two-stage conditional estimate with seasonal residual dynamics and timestamp-only exogenous variables. Trees use a shared fixed-ID 31-column array, at least 673 aligned rows, training scales, lag and rolling statistics, calendar and lead. Both paths use a station availability gate of 168 of the latest 672 readings. A baseline or alternate family may also be unavailable when history is sparse.

One family should generate both outputs for each horizon: serve the per-station curve, then sum the same 31 output values at each lead. This is an arithmetic projection of the evaluated forecasts, so it requires no second model fit. The benchmark measures 31-station prediction and feature preparation or state update; it did not time the extra summation, ingestion, transport or dashboard rendering. Keep source timestamps, lead labels and artifact versions. Default no-output behavior when any aggregate station is missing. If an alternative is invoked, serve a coherent whole-family result and label it; a mixed-model partial sum was not evaluated.

The benchmark records warm median and P95, process peak RAM, artifact size and CPU under the measured single-thread host conditions. These are planning measurements, not service guarantees. Run ingestion, concurrency, backfill, restart, and missing-reading scenarios before committing to service targets. A 15-minute issue frequency after data acceptance is proposed; the retrospective schedule was less frequent. Refit frequency and drift thresholds need local evidence, and fixed saved parameters require no retraining for this assessment.

None of these fitted artifacts supports out-of-roster stations. ESCOM differs in station identities, scaling, demand patterns and data quality. Rebuild station mapping and scales, fit with adequate local history and compare on a truly unseen local period before operational use. FY2025-informed proposals also need independent confirmation on fresh unseen observations, even for Ausgrid. Obtain approval of these six assignments before generating any integration package.

## Supplementary evidence
- Individual and aggregate comparison CSVs include errors, peaks, coverage and compute; the matched baseline and aggregate paired tables document their own supports.
- [Individual error figure](figures/shortlist_individual_mae.png), [aggregate error figure](figures/shortlist_aggregate_mae.png), [weekly peak limits](figures/aggregate_weekly_peak_limits.png).
