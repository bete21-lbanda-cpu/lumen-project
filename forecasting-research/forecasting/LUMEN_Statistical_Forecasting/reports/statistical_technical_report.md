# LUMEN statistical forecasting experiment

## Research scope

This study records the five statistical forecasting families for the ten-family LUMEN investigation. It forecasts each of 31 individual Ausgrid substations in MW. Each issue produces a fixed 672-step path. Prefixes of 4 and 96 supply the next-hour and next-day evaluations. Cross-family selection is a separate research phase.

## Canonical data and quality

| part | rows | stations | start | end | missing | negative | missing_timestamps | duplicate_timestamps | quarantined_original_observations |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| development | 175,391.000 | 31.000 | 2019-05-01 00:15:00 | 2024-04-30 23:45:00 | 171,364.000 | 22.000 | 0.000 | 0.000 | 205,633.000 |
| FY2025 | 35,040.000 | 31.000 | 2024-05-01 00:00:00 | 2025-04-30 23:45:00 | 29,111.000 | 271.000 | 0.000 | 0.000 | Unavailable |

The canonical development, reserve and quality file hashes match those in the AI inventory. The original source ZIP hashes and canonical metadata are retained. The original quarter-hour grid, source wall-clock timestamp convention, missing values and negative values are preserved. Development fitting uses the existing quarantine registry and trims only each station's leading unavailable history. No missing observation is written back or treated as an evaluation actual. Lag-based fits use original complete predictor and response tuples. A model may propagate its conditional mean across a gap as part of the internal state, with the missing observation left unchanged.

## Statistical families and fitting

| family | fitted_stations | frozen_configuration |
| --- | --- | --- |
| ETS | 31.000 | {"damped": true} |
| ARIMA | 31.000 | {"order": [1, 1, 0]} |
| SARIMA | 31.000 | {"p": 0, "season": 96} |
| SARIMAX | 31.000 | {"p": 1, "season": 96, "daily_harmonics": 2, "weekly_harmonics": 2} |
| Prophet | 31.000 | {"changepoint_prior_scale": 0.03, "seasonality_prior_scale": 4.0} |

- **ETS** uses additive error, additive trend and additive daily seasonality with period 96. The pilot screened damped and undamped trend. Initialization uses original observations in the first 28 days of the trimmed station span. Bounded conditional innovations optimisation uses the full observed span after a one-day warm-up. Missing ticks advance level and trend without a measurement update. Failed L-BFGS-B fits retry Powell. Fit records include convergence messages and parameter validity. On a complete synthetic series, the recurrence reproduced the fixed-parameter Statsmodels ETS forecast.
- **ARIMA** screens conditional Gaussian ARIMA(2,0,0) and ARIMA(1,1,0) using Statsmodels OLS, with stationarity checked on the AR polynomial. An additional native Statsmodels ARIMA(1,0,1) diagnostic confirmed that state space can retain internal missing ticks and return a finite path. The diagnostic optimiser's convergence status is recorded separately from the primary conditional fits.
- **SARIMA** estimates a native-resolution daily seasonal AR(1). The candidates compare a multiplicative short AR(1) and seasonal AR(1) to a seasonal-only AR(1), with period 96 and no temporal aggregation. The sparse recurrence is estimated on available lag tuples, using bounded coefficients and an analytic Jacobian for the multiplicative model. This is conditional fitting instead of a high-dimensional Kalman likelihood.
- **SARIMAX** uses additive timestamp regressors and a daily seasonal autoregressive disturbance. The calendar includes an intercept, weekend flag and daily and weekly Fourier pairs. The pilot screened two Fourier orders. Calendar coefficients are estimated by Statsmodels OLS on observed history, then the residuals are fitted using seasonal AR. This two-stage conditional estimate does not claim to be joint maximum likelihood. Calendar variables at forecast timestamps are known in advance.
- **Prophet** uses the Prophet Python package's preprocessing, trend breakpoints, Fourier bases, parameter serialization and prediction. The packaged Windows CmdStan binary returned WinError 623 in a diagnostic attempt. Station fits therefore use SciPy to optimise the additive linear Prophet MAP objective. The implementation uses the piecewise linear trend, Gaussian observation error, corresponding normal priors, Laplace changepoint prior, and a profiled positive observation scale. Yearly Fourier terms require at least 730 days. Checkpoint JSON retains the fitted parameters and scaling; canonical input files retain the full original history. This backend produces deterministic point forecasts.

The September pilot used the same four representative stations as the AI experiment. Two settings per family were scored on shared available pilot points. The selected settings were then evaluated on all 31 stations at the four fixed origins. June hour and day targets were missing, so those coverage entries remain zero. Final station parameters were fitted over all eligible development history through 30 April 2024. Fitted artifacts contain a 672-step reference forecast, and each successful JSON checkpoint was reloaded and checked to absolute tolerance 1e-8 MW and relative tolerance 1e-9.

## Independent FY2025 test and comparison masks

The development settings were frozen before the reserved targets were opened for scoring. The AI alignment files supply the exact issue times, station order, target timestamps and observed masks. The alignment audit confirmed 366, 365, 359 issues for the three horizons and verified original actuals and baselines. Parameters remain fixed throughout FY2025. ETS and the autoregressive models advance state using observations through each issue. Prophet projects its fitted components from the known timestamp. A trailing-week history gate requires at least 168 accepted observations, matching the AI gate. Forecasts issued with later known observations do not modify earlier paths.

| horizon_steps | mask | count | observed_points |
| --- | --- | --- | --- |
| 4.000 | all_ten_families__observed_points | 44,196.000 | 44,196.000 |
| 4.000 | all_ten_families__complete_observed_curves | 44,128.000 | 44,196.000 |
| 4.000 | all_ten_families__complete_quality_curves | 44,128.000 | 44,196.000 |
| 4.000 | all_families_plus_baselines__observed_points | 42,358.000 | 44,196.000 |
| 4.000 | all_families_plus_baselines__complete_observed_curves | 42,244.000 | 44,196.000 |
| 4.000 | all_families_plus_baselines__complete_quality_curves | 42,244.000 | 44,196.000 |
| 96.000 | all_ten_families__observed_points | 1,057,405.000 | 1,057,405.000 |
| 96.000 | all_ten_families__complete_observed_curves | 1,024,320.000 | 1,057,405.000 |
| 96.000 | all_ten_families__complete_quality_curves | 1,024,320.000 | 1,057,405.000 |
| 96.000 | all_families_plus_baselines__observed_points | 1,013,684.000 | 1,057,405.000 |
| 96.000 | all_families_plus_baselines__complete_observed_curves | 953,376.000 | 1,057,405.000 |
| 96.000 | all_families_plus_baselines__complete_quality_curves | 953,376.000 | 1,057,405.000 |
| 672.000 | all_ten_families__observed_points | 7,291,267.000 | 7,291,267.000 |
| 672.000 | all_ten_families__complete_observed_curves | 6,012,384.000 | 7,291,267.000 |
| 672.000 | all_ten_families__complete_quality_curves | 6,012,384.000 | 7,291,267.000 |
| 672.000 | all_families_plus_baselines__observed_points | 6,942,830.000 | 7,291,267.000 |
| 672.000 | all_families_plus_baselines__complete_observed_curves | 5,057,472.000 | 7,291,267.000 |
| 672.000 | all_families_plus_baselines__complete_quality_curves | 5,057,472.000 | 7,291,267.000 |

The comparison preserves individual availability, bit-packed pairwise masks, and separate ten-family and ten-family-plus-baseline masks. Original-point and complete-curve cohorts support independent checks. The quality cohort adds the archived statistical target-quality rule. Target and forecast validity are separate. See [shared scoring protocol](../COMPARISON_PROTOCOL.md) for definitions of MASE, normalised RMSE, R², peak errors, percentage metrics and aggregation. The independent archive retains dimensions for recalculating scores on alternative preregistered panels.

## FY2025 evidence

### Individual coverage and metrics

| model | horizon_steps | scored_points | coverage | target_availability | mae_mw | rmse_mw | wape_pct | mape_pct | mase | nrmse_pct | r2 | bias_mw |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ets | 4.000 | 44,196.000 | 1.000 | 0.974 | 0.780 | 1.273 | 4.066 | 6.041 | 0.461 | 6.806 | 0.986 | -0.004 |
| arima | 4.000 | 44,196.000 | 1.000 | 0.974 | 0.941 | 1.493 | 4.906 | 6.449 | 0.564 | 7.950 | 0.981 | 0.035 |
| sarima | 4.000 | 44,196.000 | 1.000 | 0.974 | 1.961 | 3.235 | 10.228 | 13.681 | 1.117 | 15.970 | 0.909 | 0.099 |
| sarimax | 4.000 | 44,196.000 | 1.000 | 0.974 | 0.656 | 1.141 | 3.424 | 5.195 | 0.392 | 6.260 | 0.989 | 0.021 |
| prophet | 4.000 | 44,196.000 | 1.000 | 0.974 | 2.951 | 4.021 | 15.392 | 24.209 | 1.724 | 20.671 | 0.860 | -0.661 |
| ets | 96.000 | 1,057,405.000 | 1.000 | 0.973 | 3.744 | 5.546 | 19.506 | 30.679 | 2.125 | 27.546 | 0.736 | 0.003 |
| arima | 96.000 | 1,057,405.000 | 1.000 | 0.973 | 5.077 | 7.434 | 26.456 | 33.349 | 2.917 | 34.586 | 0.525 | -0.026 |
| sarima | 96.000 | 1,057,405.000 | 1.000 | 0.973 | 1.949 | 3.259 | 10.158 | 14.058 | 1.104 | 15.901 | 0.909 | 0.129 |
| sarimax | 96.000 | 1,057,405.000 | 1.000 | 0.973 | 1.944 | 2.957 | 10.129 | 15.385 | 1.114 | 14.892 | 0.925 | 0.223 |
| prophet | 96.000 | 1,057,405.000 | 1.000 | 0.973 | 2.971 | 4.095 | 15.480 | 23.681 | 1.729 | 20.822 | 0.856 | -0.667 |
| ets | 672.000 | 7,291,267.000 | 1.000 | 0.975 | 4.210 | 6.079 | 21.892 | 33.916 | 2.384 | 30.065 | 0.683 | -0.007 |
| arima | 672.000 | 7,291,267.000 | 1.000 | 0.975 | 5.446 | 7.825 | 28.322 | 36.110 | 3.116 | 36.509 | 0.475 | -0.034 |
| sarima | 672.000 | 7,291,267.000 | 1.000 | 0.975 | 2.963 | 4.364 | 15.409 | 23.241 | 1.651 | 21.092 | 0.837 | 0.381 |
| sarimax | 672.000 | 7,291,267.000 | 1.000 | 0.975 | 3.033 | 4.328 | 15.770 | 25.348 | 1.746 | 22.140 | 0.839 | 0.653 |
| prophet | 672.000 | 7,291,267.000 | 1.000 | 0.975 | 2.977 | 4.097 | 15.481 | 23.577 | 1.732 | 20.849 | 0.856 | -0.693 |

### Statistical rows on the shared ten-family points

| model | horizon_steps | scored_points | mae_mw | rmse_mw | wape_pct | mase | peak_mae_mw | peak_timing_mae_hours |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| ets | 4.000 | 44,196.000 | 0.780 | 1.273 | 4.066 | 0.461 | 0.777 | 0.193 |
| arima | 4.000 | 44,196.000 | 0.941 | 1.493 | 4.906 | 0.564 | 0.960 | 0.239 |
| sarima | 4.000 | 44,196.000 | 1.961 | 3.235 | 10.228 | 1.117 | 1.998 | 0.162 |
| sarimax | 4.000 | 44,196.000 | 0.656 | 1.141 | 3.424 | 0.392 | 0.645 | 0.163 |
| prophet | 4.000 | 44,196.000 | 2.951 | 4.021 | 15.392 | 1.724 | 2.944 | 0.167 |
| ets | 96.000 | 1,057,405.000 | 3.744 | 5.546 | 19.506 | 2.125 | 4.012 | 3.443 |
| arima | 96.000 | 1,057,405.000 | 5.077 | 7.434 | 26.456 | 2.917 | 7.530 | 10.354 |
| sarima | 96.000 | 1,057,405.000 | 1.949 | 3.259 | 10.158 | 1.104 | 2.430 | 3.623 |
| sarimax | 96.000 | 1,057,405.000 | 1.944 | 2.957 | 10.129 | 1.114 | 2.331 | 3.033 |
| prophet | 96.000 | 1,057,405.000 | 2.971 | 4.095 | 15.480 | 1.729 | 3.485 | 2.819 |
| ets | 672.000 | 7,291,267.000 | 4.210 | 6.079 | 21.892 | 2.384 | 6.227 | 64.007 |
| arima | 672.000 | 7,291,267.000 | 5.446 | 7.825 | 28.322 | 3.116 | 11.683 | 82.704 |
| sarima | 672.000 | 7,291,267.000 | 2.963 | 4.364 | 15.409 | 1.651 | 5.456 | 74.078 |
| sarimax | 672.000 | 7,291,267.000 | 3.033 | 4.328 | 15.770 | 1.746 | 4.926 | 56.816 |
| prophet | 672.000 | 7,291,267.000 | 2.977 | 4.097 | 15.481 | 1.732 | 5.568 | 50.810 |

### Issue availability and failures

| family | issues | available_issues | insufficient_recent_history_issues | fit_failed_issues | forecast_failed_issues | model_failure_rate_pct |
| --- | --- | --- | --- | --- | --- | --- |
| arima | 11,346.000 | 11,346.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| ets | 11,346.000 | 11,346.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| prophet | 11,346.000 | 11,346.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sarima | 11,346.000 | 11,346.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| sarimax | 11,346.000 | 11,346.000 | 0.000 | 0.000 | 0.000 | 0.000 |

Station and calendar breakdowns are in the CSV exports. For comparisons with persistence or seasonal-naive forecasts, use the all-families-plus-baselines panel and its common mask. A blank score indicates an undefined denominator or no eligible scored points. No family was removed.

![Next hour](../figures/actual_vs_predicted_h4.png)
![Next day](../figures/actual_vs_predicted_h96.png)
![Next week](../figures/actual_vs_predicted_h672.png)
![Station results](../figures/station_heatmap.png)
![Monthly trends](../figures/monthly_mae.png)
![Peak demand](../figures/peak_demand.png)
![Baseline comparison](../figures/baselines.png)

## Computational measurements

CPU: Intel(R) Core(TM) i7-8665U CPU @ 1.90GHz. Logical processors: 8. Recorded RAM: 7.81 GiB. Threads limited to one. Python 3.12.14. Process CPU time is recorded for parameter fits. A percentage CPU-utilisation estimate is unavailable. Peak RAM is the process lifetime resident-set peak rather than RAM attributable solely to one model. Fit times and fixed-parameter replay plus forecast times are recorded as separate stages.

| family | fit_seconds | state_update_and_inference_seconds | model_bytes | peak_process_rss_mb_x |
| --- | --- | --- | --- | --- |
| arima | 0.045 | 0.073 | 17,698.000 | 661.480 |
| ets | 0.532 | 0.071 | 19,979.000 | 661.480 |
| prophet | 1.261 | 0.473 | 25,137.000 | 661.480 |
| sarima | 0.107 | 0.072 | 17,602.000 | 661.480 |
| sarimax | 0.952 | 0.267 | 17,982.000 | 661.480 |

| Package | Version |
| --- | --- |
| numpy | 2.3.5 |
| pandas | 3.0.1 |
| scipy | 1.18.1 |
| statsmodels | 0.15.0 |
| prophet | 1.5.0 |
| cmdstanpy | 1.3.2 |
| stanio | 0.5.1 |
| holidays | 0.109 |
| numba | 0.68.1 |
| llvmlite | 0.50.0 |
| matplotlib | 3.11.2 |
| joblib | 1.6.0 |
| threadpoolctl | 3.7.0 |
| tqdm | 4.70.1 |
| python-dateutil | 2.9.0.post0 |

![Runtime](../figures/runtime.png)
![Convergence and failures](../figures/convergence_and_failures.png)

## Limitations and reproduction

Seasonal parameters rely on observed lag tuples, so periods with gaps contribute fewer conditional residuals. The state propagation is deterministic and does not quantify missing-state uncertainty. Static Prophet trends can extrapolate without within-year adaptation. The shared intersection can exclude difficult issue and station combinations; use individual coverage and pairwise masks to examine this. Forecast paths overlap across successive issues, so errors within the FY2025 archive are correlated. These data represent 31 Ausgrid substations.

Run the master stages in [README](../README.md). The comparison inputs follow the existing AI schema without modifying that evidence. Consolidated scores use shared metric code for both the AI and statistical members. The separate comparison evidence includes the saved statistical parameters, data hashes, original forecasts, metrics, mask counts and software versions. The hashes in the evidence manifests document the artifacts.
