# LUMEN AI load forecasting

## Scope and evidence

Forecast 15-minute demand for each of 31 Ausgrid substations and assess whether five AI approaches improve on historical reference forecasts. Each model produces one 672-step path. The first 4 and 96 steps are the hour and day forecasts.

All five AI families are retained for a separate comparison with the five statistical families. The development screen fixed one configuration within each family before FY2025. The frozen records preserve that chronology. This report documents the experiment and leaves model selection to the comparative investigation.

## Data, audit and preprocessing

| index | start | end | missing | negative | duplicate_timestamps | missing_timestamps |
| --- | --- | --- | --- | --- | --- | --- |
| development | 2019-05-01 00:15:00 | 2024-04-30 23:45:00 | 171,364.000 | 22.000 | 0.000 | 0.000 |
| FY2025 | 2024-05-01 00:00:00 | 2025-04-30 23:45:00 | 29,111.000 | 271.000 | 0.000 | 0.000 |

The canonical archives are aligned by station name and use a continuous 15-minute grid in MW. The audit records SHA-256 hashes of the canonical archives, quality registry and original source ZIPs. See the per-station audit for negative observations, long gaps, leading gaps and quantiles. The fit view excludes 205,633 finite development cells flagged by the existing repeat-block registry. Strathfield South contributes only after records begin. Zero plus a mask encodes unavailable features, with no reconstructed readings. Observed negatives are retained and evaluation targets are never filled.

![Historical profiles](../figures/historical_profiles.png)

## Model design

The three global tree models use station one-hot indicators, normalized lags, trailing means, standard deviations, extrema, demand changes, future calendar and lead, and daily and weekly history aligned to the requested lead. Each predicts one lead directly and can be called across all 672 leads. Training samples include all four short leads and randomly sampled longer leads.

The LSTM and Transformer use tokens containing eight consecutive demand readings, eight validity masks and historical time encodings. The LSTM reads these sequentially. The Transformer uses learned positions, four attention heads and feedforward blocks. Both use a station embedding and predict a full residual path over an observed historical seasonal template. Future calendar features are known at issue time. Global models pool training observations and preserve station identity and station-specific median absolute demand scaling.

A September pilot compared pooled Extra Trees with four single-station Extra Trees fits. The local fits each used 300 sampled histories. This small comparison informs the trade-off between pooling and fitting separate artifacts.

| station | horizon | matched_points | local_training_rows | global_mae_mw | local_mae_mw |
| --- | --- | --- | --- | --- | --- |
| Waverley 132_11kV | 4.000 | 4.000 | 4,721.000 | 1.561 | 0.335 |
| Waverley 132_11kV | 96.000 | 96.000 | 4,721.000 | 1.437 | 0.992 |
| Waverley 132_11kV | 672.000 | 672.000 | 4,721.000 | 1.835 | 1.165 |
| Blakehurst 33_11kV | 4.000 | 4.000 | 4,650.000 | 0.988 | 0.292 |
| Blakehurst 33_11kV | 96.000 | 96.000 | 4,650.000 | 1.415 | 1.019 |
| Blakehurst 33_11kV | 672.000 | 672.000 | 4,650.000 | 1.341 | 1.078 |
| Narrabeen 33_11kV | 4.000 | 4.000 | 4,663.000 | 0.109 | 0.152 |
| Narrabeen 33_11kV | 96.000 | 96.000 | 4,663.000 | 0.759 | 0.684 |
| Narrabeen 33_11kV | 672.000 | 672.000 | 4,663.000 | 0.667 | 0.636 |
| Strathfield South 132_11kV | 4.000 | 4.000 | 4,608.000 | 2.575 | 5.120 |
| Strathfield South 132_11kV | 96.000 | 96.000 | 4,608.000 | 1.398 | 3.762 |
| Strathfield South 132_11kV | 672.000 | 672.000 | 4,608.000 | 2.052 | 4.166 |

## Pilot and expanding windows

The September 2023 pilot used Waverley 132_11kV, Blakehurst 33_11kV, Narrabeen 33_11kV, Strathfield South 132_11kV. See the pilot predictions and runtime metadata in the results folder. At this issue the preceding 24 hours had no observed readings for any station. The weekly input gate preserves the fixed issue and leaves persistence and daily reference forecasts unavailable where their source observations are missing.

Full validation used 2023-06-30 23:45, 2023-09-30 23:45, 2023-12-31 23:45, 2024-03-31 23:45. Training targets and fitted scales were restricted to each outer fitting window. Neural and XGBoost early stopping used a chronological split inside that window. Two configurations per family were screened at the June origin. The June next-hour and next-day actuals were entirely missing, so only its weekly curve could be scored. The fastest configuration within 5% of each family's lowest available common AI MAE was carried into the three remaining folds. Mean development scores use three scoreable origins for the hour and day and four for the week. Validation used up to 4,200 sampled origin-station pairs per configuration and final refits used up to 9,000. Sampling covers the eligible fitting period and bounds CPU and RAM use.

| horizon | model | mae |
| --- | --- | --- |
| 4.000 | extra_trees_0 | 1.000 |
| 4.000 | lstm_0 | 1.009 |
| 4.000 | random_forest_0 | 0.706 |
| 4.000 | transformer_0 | 1.069 |
| 4.000 | xgboost_0 | 1.002 |
| 96.000 | extra_trees_0 | 2.113 |
| 96.000 | lstm_0 | 1.561 |
| 96.000 | random_forest_0 | 1.623 |
| 96.000 | transformer_0 | 1.646 |
| 96.000 | xgboost_0 | 1.655 |
| 672.000 | extra_trees_0 | 1.992 |
| 672.000 | lstm_0 | 2.972 |
| 672.000 | random_forest_0 | 2.015 |
| 672.000 | transformer_0 | 2.914 |
| 672.000 | xgboost_0 | 2.012 |

| model | candidate | mean_validation_mae_mw | refit_rounds |
| --- | --- | --- | --- |
| Extra Trees | 0.000 | 1.731 | 32.000 |
| Random Forest | 0.000 | 1.505 | 24.000 |
| XGBoost | 0.000 | 1.602 | 136.000 |
| LSTM | 0.000 | 1.960 | 4.000 |
| Transformer | 0.000 | 1.980 | 6.000 |

| model | candidate | mean_mae_mw | fit_seconds | selected |
| --- | --- | --- | --- | --- |
| Extra Trees | 0.000 | 2.104 | 48.399 | True |
| Extra Trees | 1.000 | 2.208 | 97.629 | False |
| Random Forest | 0.000 | 2.172 | 43.626 | True |
| Random Forest | 1.000 | 2.229 | 112.308 | False |
| XGBoost | 0.000 | 2.227 | 8.211 | True |
| XGBoost | 1.000 | 2.237 | 10.784 | False |
| LSTM | 0.000 | 2.366 | 15.744 | True |
| LSTM | 1.000 | 2.321 | 74.911 | False |
| Transformer | 0.000 | 2.305 | 30.833 | True |
| Transformer | 1.000 | 2.444 | 267.990 | False |

### September coverage stress case

This origin tests forecast behavior after a full day without updates. The week scores below show how each model handles masked history. The neural decoder falls back to an older seasonal template or trailing mean where its primary reference is unavailable. The table measures the resulting performance on common AI targets.

| family | MAE (MW) | coverage |
| --- | --- | --- |
| Extra Trees | 2.180 | 1.000 |
| Random Forest | 2.273 | 1.000 |
| XGBoost | 2.312 | 1.000 |
| LSTM | 5.732 | 1.000 |
| Transformer | 5.566 | 1.000 |

![LSTM losses](../figures/lstm_loss.png)

![Transformer losses](../figures/transformer_loss.png)

## Independent FY2025 test

The final models were fitted through 30 April 2024. Only after configurations were frozen and refits saved did the runner open FY2025. The schedule includes the development endpoint and one rotating-hour issue each calendar day. Each metric table trims origins at the end of each horizon. The saved statistical issue arrays were checked against the AI schedule at all three horizons. The origins matched exactly. Predictions use only data at or before each issue. Point scoring uses original finite targets and compares all methods on a common mask. The statistical experiment additionally applies complete-curve and quality-cohort filters, so the published tables require a shared scoring mask for direct numerical comparison.

WAPE divides total absolute error by total absolute actual demand when above 0.000001 MW. MAPE uses actuals greater than 0.000001 MW. Bias is forecast minus actual. Coverage is scored points divided by observed target points. Peak magnitude, underforecast and timing use complete curves. Monthly groupings use issue month.

| horizon | model | valid_predictions | mae | rmse | wape | mape | bias | persistence_improvement_pct | daily_naive_improvement_pct | weekly_naive_improvement_pct |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4.000 | persistence | 42,358.000 | 1.010 | 1.566 | 5.264 | 6.703 | 0.007 | 0.000 | 45.895 | 58.370 |
| 4.000 | daily_naive | 42,358.000 | 1.867 | 3.327 | 9.728 | 12.397 | -0.098 | -84.825 | 0.000 | 23.058 |
| 4.000 | weekly_naive | 42,358.000 | 2.426 | 4.107 | 12.644 | 16.919 | -0.043 | -140.213 | -29.967 | 0.000 |
| 4.000 | extra_trees | 42,358.000 | 1.190 | 1.880 | 6.200 | 11.141 | 0.042 | -17.797 | 36.266 | 50.961 |
| 4.000 | random_forest | 42,358.000 | 1.130 | 1.899 | 5.889 | 10.754 | 0.006 | -11.882 | 39.466 | 53.424 |
| 4.000 | xgboost | 42,358.000 | 1.034 | 1.642 | 5.390 | 9.720 | -0.057 | -2.406 | 44.593 | 57.369 |
| 4.000 | lstm | 42,358.000 | 2.360 | 4.032 | 12.298 | 16.659 | 0.253 | -133.637 | -26.410 | 2.737 |
| 4.000 | transformer | 42,358.000 | 2.358 | 3.974 | 12.290 | 16.441 | -0.067 | -133.485 | -26.328 | 2.801 |
| 96.000 | persistence | 1,013,684.000 | 5.066 | 7.434 | 26.435 | 33.468 | -0.013 | 0.000 | -170.320 | -121.954 |
| 96.000 | daily_naive | 1,013,684.000 | 1.874 | 3.381 | 9.779 | 12.589 | -0.038 | 63.007 | 0.000 | 17.892 |
| 96.000 | weekly_naive | 1,013,684.000 | 2.283 | 3.784 | 11.910 | 16.137 | -0.062 | 54.946 | -21.791 | 0.000 |
| 96.000 | extra_trees | 1,013,684.000 | 1.569 | 2.574 | 8.185 | 13.191 | 0.044 | 69.038 | 16.304 | 31.279 |
| 96.000 | random_forest | 1,013,684.000 | 1.549 | 2.581 | 8.083 | 12.836 | 0.017 | 69.425 | 17.349 | 32.137 |
| 96.000 | xgboost | 1,013,684.000 | 1.569 | 2.577 | 8.186 | 13.123 | 0.026 | 69.034 | 16.293 | 31.270 |
| 96.000 | lstm | 1,013,684.000 | 2.257 | 3.735 | 11.778 | 16.060 | 0.054 | 55.444 | -20.443 | 1.107 |
| 96.000 | transformer | 1,013,684.000 | 2.249 | 3.720 | 11.737 | 15.916 | -0.082 | 55.599 | -20.024 | 1.451 |
| 672.000 | persistence | 6,942,830.000 | 5.430 | 7.815 | 28.317 | 36.128 | -0.028 | 0.000 | -112.094 | -136.854 |
| 672.000 | daily_naive | 6,942,830.000 | 2.560 | 4.310 | 13.351 | 17.209 | -0.037 | 52.851 | 0.000 | -11.674 |
| 672.000 | weekly_naive | 6,942,830.000 | 2.293 | 3.815 | 11.955 | 16.259 | -0.040 | 57.780 | 10.454 | 0.000 |
| 672.000 | extra_trees | 6,942,830.000 | 1.942 | 3.106 | 10.127 | 15.495 | 0.041 | 64.237 | 24.148 | 15.293 |
| 672.000 | random_forest | 6,942,830.000 | 1.955 | 3.152 | 10.196 | 15.353 | 0.037 | 63.993 | 23.632 | 14.716 |
| 672.000 | xgboost | 6,942,830.000 | 1.981 | 3.165 | 10.330 | 15.801 | 0.040 | 63.521 | 22.631 | 13.599 |
| 672.000 | lstm | 6,942,830.000 | 2.286 | 3.794 | 11.923 | 16.270 | -0.075 | 57.895 | 10.698 | 0.273 |
| 672.000 | transformer | 6,942,830.000 | 2.279 | 3.784 | 11.886 | 16.262 | -0.031 | 58.027 | 10.977 | 0.584 |

The results above use the original AI experiment scoring masks. The separate shared scoring export defines the keys, eligibility and aggregation for comparing AI and statistical forecasts. Keep the original scores as evidence of each experiment's individual protocol.

### Individual coverage and peak demand

| horizon | model | coverage | complete_peak_curves | peak_mae | peak_underforecast | peak_timing_hours |
| --- | --- | --- | --- | --- | --- | --- |
| 4.000 | extra_trees | 1.000 | 11,032.000 | 1.218 | 0.710 | 0.164 |
| 4.000 | random_forest | 1.000 | 11,032.000 | 1.147 | 0.674 | 0.175 |
| 4.000 | xgboost | 1.000 | 11,032.000 | 1.046 | 0.650 | 0.172 |
| 4.000 | lstm | 1.000 | 11,032.000 | 2.397 | 1.051 | 0.169 |
| 4.000 | transformer | 1.000 | 11,032.000 | 2.384 | 1.210 | 0.175 |
| 96.000 | extra_trees | 1.000 | 10,670.000 | 2.083 | 1.751 | 2.832 |
| 96.000 | random_forest | 1.000 | 10,670.000 | 1.974 | 1.521 | 2.848 |
| 96.000 | xgboost | 1.000 | 10,670.000 | 1.993 | 1.494 | 2.854 |
| 96.000 | lstm | 1.000 | 10,670.000 | 3.103 | 1.511 | 3.202 |
| 96.000 | transformer | 1.000 | 10,670.000 | 3.075 | 1.544 | 3.173 |
| 672.000 | extra_trees | 1.000 | 8,947.000 | 4.610 | 4.514 | 54.236 |
| 672.000 | random_forest | 1.000 | 8,947.000 | 4.254 | 4.090 | 53.550 |
| 672.000 | xgboost | 1.000 | 8,947.000 | 4.150 | 3.940 | 54.237 |
| 672.000 | lstm | 1.000 | 8,947.000 | 3.573 | 1.823 | 60.270 |
| 672.000 | transformer | 1.000 | 8,947.000 | 3.571 | 1.810 | 59.066 |

![Next hour](../figures/actual_forecast_4.png)

![Next day](../figures/actual_forecast_96.png)

![Next week](../figures/actual_forecast_672.png)

![Station heatmap](../figures/station_error_heatmap.png)

![Monthly MAE](../figures/monthly_mae.png)

![Error distribution](../figures/error_distribution.png)

## Engineering performance

The host used an Intel(R) Core(TM) i7-8665U CPU @ 1.90GHz with 4 physical cores, 8 logical processors and 7.8 GiB RAM. Free storage at the audit was 22.1 GiB. The display device was Intel(R) UHD Graphics 620. CUDA availability was False. No dedicated CUDA memory was available. Python 3.12.14 ran with a two-thread training limit.

| Package | Version |
| --- | --- |
| numpy | 2.3.5 |
| pandas | 3.0.1 |
| scipy | 1.18.1 |
| scikit-learn | 1.9.1 |
| joblib | 1.6.0 |
| xgboost | 3.4.1 |
| torch | 2.15.0+cpu |
| matplotlib | 3.11.2 |

| model | fit_seconds | inference_ms_per_issue | model_mb | peak_process_ram_mb | device |
| --- | --- | --- | --- | --- | --- |
| Extra Trees | 105.705 | 188.121 | 4.336 | 1,055.094 | cpu |
| Random Forest | 102.519 | 194.598 | 2.305 | 1,055.094 | cpu |
| XGBoost | 9.951 | 215.237 | 0.361 | 1,055.094 | cpu |
| LSTM | 30.343 | 8.484 | 0.115 | 1,055.094 | cpu |
| Transformer | 42.421 | 8.206 | 0.117 | 1,055.094 | cpu |

The most expensive screened setting was **Transformer candidate 1** at 268.0 seconds in the June fold. The memory figure is process-wide peak resident RAM and includes preparation and earlier work in the same run. GPU and CUDA availability and the exact software versions are in the audit JSON. Timings are for this host. Forecasts may miss abrupt changes, high demand or shifts in seasonal patterns, especially at longer leads. Sparse histories reduce issue coverage. These observations describe the Ausgrid data.

## Artifact reuse and reproduction

All five final artifacts include fitted scales, architecture or feature metadata, station names and issue rules. Each passed a save/reload forecast comparison. See the README for independent inference and the master runner. For comparisons against ETS, ARIMA, SARIMA, SARIMAX or Prophet, use shared origins, station data, input availability, target masks and metrics. The existing statistical numbers use different scoring eligibility.

Figures are available in PNG and SVG. Independent prediction archives store the model name, station, origin, relative target time, actual, prediction, error and eligibility.
