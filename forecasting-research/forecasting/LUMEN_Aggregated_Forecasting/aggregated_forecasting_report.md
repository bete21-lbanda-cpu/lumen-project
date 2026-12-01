# LUMEN bottom-up aggregated demand forecasting

## Scope and electrical interpretation

This experiment sums the original 31 individual station forecasts for ten model families and three baselines. It measures the **combined recorded demand of the 31 selected Ausgrid zone substations** in MW. The original 15-minute grid and forecasts are used without retraining.

The archived station identifiers have these primary/secondary voltage suffixes: {'132_11kV': 19, '33_11kV': 12}. All selected identifiers indicate an 11 kV secondary. Ausgrid describes its published zone dataset as interval measurements at the boundary between sub-transmission and distribution. The differing primary voltage labels do not establish a metering hierarchy among these 31. The delivered CSV/NPZ metadata identify stations and demand measurements. The public planning portal provides infrastructure layers, but the available evidence does not establish historical connectivity, switching state, metering boundaries or any overlap for these 31 throughout the evaluation period. Upstream/downstream overlap cannot be verified or ruled out. This subtotal is not a total for the full Ausgrid network or a certified electrically non-overlapping load sum.

Sources: [Ausgrid distribution zone substation data](https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data), [Ausgrid planning report and mapping access](https://www.ausgrid.com.au/about-us/regulation-and-compliance/network-planning/dtapr), [Ausgrid voltage classes](https://www.ausgrid.com.au/asp-and-contractors/technical-document-library/ns210). See [station scope](tables/station_scope.csv) for original names.

## Alignment, eligibility and denominators

The original AI and statistical comparison manifests supplied the exact issue timestamps and station order. For every horizon, the original 15-minute leads and target timestamps were checked against the canonical grid. Observed values and missing masks matched the saved arrays, allowing for the original AI storage precision. A forecast sum is calculated only where all 31 predictions are finite. An actual sum is calculated only where all 31 original observations are finite. Negative readings remain signed, and missing values are excluded from totals and scores.

The primary panel requires a complete actual and all 13 complete forecasts at the same issue and lead, so every baseline comparison uses identical support. A second panel requires the ten families only. Both masks were independently reconstructed and checked against the station masks. Per-family coverage and reasons for unavailable totals appear separately. Counts are forecast points, so overlapping curves can contain the same target timestamp.

| horizon_steps | scheduled_origins | possible_points | eligible_actual_points | matched_13_scored_points | matched_ten_scored_points | excluded_missing_actual | excluded_missing_at_least_one_forecast | complete_peak_curves |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 4.000 | 366.000 | 1,464.000 | 1,416.000 | 1,354.000 | 1,416.000 | 48.000 | 62.000 | 334.000 |
| 96.000 | 365.000 | 35,040.000 | 34,017.000 | 32,358.000 | 34,017.000 | 1,023.000 | 1,659.000 | 215.000 |
| 672.000 | 359.000 | 241,248.000 | 234,391.000 | 221,614.000 | 234,391.000 | 6,857.000 | 12,777.000 | 94.000 |

Aggregate MASE uses the mean absolute lag-96 change between quality-accepted complete development totals, fixed for FY2025. The scale is **44.806 MW** from 90,440 eligible pairs. NRMSE divides aggregate RMSE by mean absolute aggregate demand in that same eligible development history, **602.907 MW**. Validation refits neither the models nor the scales on subsequent observations: each scale uses data through its own issue only. MAPE uses positive actual totals above 0.000001 MW; WAPE uses total absolute error over total absolute actual demand. Undefined denominators and empty evaluations are blank. Bias is forecast minus actual. R² uses the observed aggregate mean on the corresponding scoring mask.

![Historical total](figures/historical_aggregate_demand.png)
![Daily pattern](figures/daily_aggregate_pattern.png)
![Weekly pattern](figures/weekly_aggregate_pattern.png)

## Independent FY2025 results

| horizon_steps | model | mae_mw | rmse_mw | wape_pct | bias_mw | mase |
| --- | --- | --- | --- | --- | --- | --- |
| 4.000 | ETS | 13.477 | 19.877 | 2.264 | -0.606 | 0.301 |
| 96.000 | ETS | 79.655 | 104.557 | 13.400 | -0.624 | 1.778 |
| 672.000 | ETS | 93.456 | 120.809 | 15.713 | -1.291 | 2.086 |
| 4.000 | ARIMA | 21.289 | 28.882 | 3.576 | 0.654 | 0.475 |
| 96.000 | ARIMA | 123.079 | 158.023 | 20.705 | 0.229 | 2.747 |
| 672.000 | ARIMA | 132.106 | 167.704 | 22.211 | -0.101 | 2.948 |
| 4.000 | SARIMA | 48.675 | 70.902 | 8.176 | 1.091 | 1.086 |
| 96.000 | SARIMA | 47.881 | 71.366 | 8.055 | 3.296 | 1.069 |
| 672.000 | SARIMA | 71.906 | 95.366 | 12.089 | 11.646 | 1.605 |
| 4.000 | SARIMAX | 12.520 | 18.578 | 2.103 | 0.345 | 0.279 |
| 96.000 | SARIMAX | 46.201 | 64.157 | 7.772 | 7.703 | 1.031 |
| 672.000 | SARIMAX | 73.287 | 95.449 | 12.322 | 21.354 | 1.636 |
| 4.000 | Prophet | 64.098 | 82.555 | 10.766 | -20.938 | 1.431 |
| 96.000 | Prophet | 64.166 | 84.950 | 10.795 | -20.598 | 1.432 |
| 672.000 | Prophet | 64.334 | 85.020 | 10.816 | -21.503 | 1.436 |
| 4.000 | Extra Trees | 28.966 | 42.105 | 4.865 | 1.075 | 0.646 |
| 96.000 | Extra Trees | 38.772 | 58.592 | 6.523 | 1.551 | 0.865 |
| 672.000 | Extra Trees | 50.235 | 73.791 | 8.446 | 1.476 | 1.121 |
| 4.000 | Random Forest | 27.024 | 40.924 | 4.539 | -0.033 | 0.603 |
| 96.000 | Random Forest | 38.399 | 58.875 | 6.460 | 0.742 | 0.857 |
| 672.000 | Random Forest | 50.929 | 74.883 | 8.563 | 1.371 | 1.137 |
| 4.000 | XGBoost | 22.960 | 33.628 | 3.857 | -1.937 | 0.512 |
| 96.000 | XGBoost | 37.905 | 58.039 | 6.377 | 1.045 | 0.846 |
| 672.000 | XGBoost | 50.473 | 74.261 | 8.486 | 1.467 | 1.126 |
| 4.000 | LSTM | 65.491 | 101.283 | 11.000 | 7.507 | 1.462 |
| 96.000 | LSTM | 62.065 | 92.767 | 10.441 | 1.929 | 1.385 |
| 672.000 | LSTM | 63.235 | 94.608 | 10.632 | -2.076 | 1.411 |
| 4.000 | Transformer | 65.348 | 99.485 | 10.976 | -2.397 | 1.458 |
| 96.000 | Transformer | 61.785 | 92.313 | 10.394 | -2.315 | 1.379 |
| 672.000 | Transformer | 62.892 | 94.256 | 10.574 | -0.764 | 1.404 |
| 4.000 | Persistence | 24.130 | 32.391 | 4.053 | 0.100 | 0.539 |
| 96.000 | Persistence | 122.927 | 157.741 | 20.680 | -0.486 | 2.744 |
| 672.000 | Persistence | 131.922 | 167.451 | 22.180 | -0.787 | 2.944 |
| 4.000 | Daily seasonal naïve | 47.429 | 72.857 | 7.966 | -3.178 | 1.059 |
| 96.000 | Daily seasonal naïve | 46.839 | 74.111 | 7.880 | -0.774 | 1.045 |
| 672.000 | Daily seasonal naïve | 66.124 | 98.432 | 11.117 | -0.717 | 1.476 |
| 4.000 | Weekly seasonal naïve | 68.811 | 103.819 | 11.558 | -1.679 | 1.536 |
| 96.000 | Weekly seasonal naïve | 63.412 | 94.430 | 10.668 | -1.679 | 1.415 |
| 672.000 | Weekly seasonal naïve | 63.887 | 95.437 | 10.741 | -0.987 | 1.426 |

These are retrospective descriptive estimates. Model-family rankings use FY2025 and do not establish a final deployment choice. Model MAE improvement is computed on the shared 13-member mask, relative to each baseline separately. The monthly table groups by issue month and records support so an incomplete month can be identified.

![Hour forecasts](figures/archived_forecast_h4.png)
![Day forecasts](figures/archived_forecast_h96.png)
![Week forecasts](figures/archived_forecast_h672.png)
![Aggregate MAE](figures/aggregate_mae_mw.png)
![Aggregate RMSE](figures/aggregate_rmse_mw.png)
![Aggregate WAPE](figures/aggregate_wape_pct.png)
![Baseline comparison](figures/aggregate_improvement_vs_baselines.png)
![Monthly results](figures/monthly_aggregate_mae.png)

## Station versus aggregate error

Station-pooled WAPE and aggregate WAPE are computed on exactly the same issue/lead rows with 31 matched stations. The former uses sum of absolute station errors divided by sum of absolute station actuals. The latter takes absolute errors and denominators after combining station totals. The cancellation ratio, which uses no demand denominator, is one minus the sum of absolute aggregate errors divided by the sum of absolute station errors. The absolute-error sums combine MW terms over scored points and are not energy units. The error correlation matrix uses Pearson correlation between paired station error series; overlapping forecast points make these descriptive estimates.

| horizon | individual_lowest_WAPE | lowest_individual_WAPE_pct | aggregate_lowest_WAPE | lowest_aggregate_WAPE_pct | changed_ranks | min_cancel_pct | max_cancel_pct |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Next hour | SARIMAX | 3.397 | SARIMAX | 2.103 | 3.000 | 10.652 | 44.032 |
| Next day | Random Forest | 8.064 | XGBoost | 6.377 | 2.000 | 11.225 | 31.583 |
| Next week | Extra Trees | 10.109 | Extra Trees | 8.446 | 4.000 | 10.703 | 30.525 |

Rank changes use pooled WAPE on the same complete support. They reflect both error differences and which station errors offset each other. Differences in MW between a whole aggregate and an average station are not compared as like units of performance. Signed aggregate bias, fractions and sums of positive and negative errors, and all error correlations are retained. The cancellation ratio is not a significance test.

![Relative station versus aggregate performance](figures/individual_vs_aggregate_wape.png)
![Cancellation and error correlation](figures/error_cancellation.png)
![Hour error correlations](figures/station_error_correlations_h4.png)
![Day error correlations](figures/station_error_correlations_h96.png)
![Week error correlations](figures/station_error_correlations_h672.png)

## Coincident peak and development folds

Peak calculations use only forecasts with every target lead scored in the primary matched panel. They compare the maximum of each already summed curve. Recorded quantities include absolute magnitude error, timing error in hours, signed peak bias, underprediction frequency, mean shortfall across all curves, mean shortfall when underpredicting, and mean shortfall at the actual peak time. The earliest occurrence breaks a tie. Point estimates for a horizon still include eligible points on incomplete curves, so peak support can be substantially smaller.

![Peak performance](figures/aggregate_peak_performance.png)

Development uses each of the four saved approved issues. These are the primary scored point counts, shared across all participants:

| fold | 4 | 96 | 672 |
| --- | --- | --- | --- |
| 2023-06-30 | 0.000 | 0.000 | 0.000 |
| 2023-09-30 | 0.000 | 0.000 | 0.000 |
| 2023-12-31 | 0.000 | 0.000 | 570.000 |
| 2024-03-31 | 2.000 | 94.000 | 572.000 |

## Monday demonstration

- Forecast issue: **2024-05-05 23:45:00**.
- Displayed target interval: **2024-05-06 00:00:00 through 2024-05-06 23:45:00**. This is a full 96 quarter-hour Monday.
- The original next-day schedule has **0** Sunday 23:45 issues. Mode: **additional_frozen_model_inference**.
- The display uses the earliest Monday with complete 31-station actuals and a fully observed preceding seven-day history. This is a coverage filter selected for display. No forecast errors were used to choose the date.
- The forecasts use only accepted inputs available through issue. When labelled additional frozen inference, this example is excluded from all original FY2025 summary metrics. The canonical source uses wall-clock timestamps, with no time zone conversion in this study.

| model | mae_mw | rmse_mw | wape_pct | bias_mw | peak_magnitude_mae_mw | peak_timing_mae_hours |
| --- | --- | --- | --- | --- | --- | --- |
| ETS | 39.155 | 54.118 | 6.503 | 20.021 | 14.550 | 0.750 |
| ARIMA | 95.347 | 117.851 | 15.835 | -51.895 | 256.692 | 17.750 |
| SARIMA | 32.307 | 45.929 | 5.365 | -12.272 | 36.835 | 0.250 |
| SARIMAX | 47.886 | 55.338 | 7.953 | 33.561 | 4.337 | 0.500 |
| Prophet | 38.339 | 45.706 | 6.367 | -21.521 | 46.237 | 0.750 |
| Extra Trees | 29.500 | 36.635 | 4.899 | -15.253 | 32.549 | 0.000 |
| Random Forest | 30.754 | 39.915 | 5.108 | -22.498 | 38.475 | 0.000 |
| XGBoost | 26.655 | 34.374 | 4.427 | -5.138 | 13.056 | 0.000 |
| LSTM | 57.286 | 62.560 | 9.514 | -57.286 | 82.357 | 0.000 |
| Transformer | 63.790 | 68.029 | 10.594 | -63.790 | 83.027 | 0.000 |
| Persistence | 93.837 | 116.444 | 15.584 | -48.635 | 254.493 | 17.750 |
| Daily seasonal naïve | 29.632 | 49.342 | 4.921 | -19.178 | 20.153 | 0.250 |
| Weekly seasonal naïve | 68.306 | 72.322 | 11.344 | -68.306 | 92.869 | 0.000 |

![Monday curves](figures/monday_frozen_forecasts.png)

## Reproduction and files

The notebook uses a compact exact slice of an original saved 96-step issue from all participants. It computes the 31-station sum, shared mask, metrics, comparison and coincident peak from those observed and predicted station arrays. Its final cells can read the full summary evidence and full aggregate archive when available. The large aggregate forecast archive is a separate deliverable. Full station-level arrays remain in the original AI and statistical workspaces. See README.md for execution order and the input integrity list for hashes. No model tuning or final deployment decision is part of this analysis.
