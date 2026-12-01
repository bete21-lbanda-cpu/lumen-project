# LUMEN comparative engineering analysis

## Evidence and scope

This study compares ten saved model families at the original FY2025 issue times for 31 Ausgrid substations. The comparison uses observed demand on the preserved common mask. Identical station names, issue times and original actual values were checked. Forecast parameters and forecasts are held fixed. Weighting is exploratory because FY2025 results were examined before these criteria were specified.

| horizon_steps | common_points | issue_clusters | contributing_issue_clusters |
| --- | --- | --- | --- |
| 4.000 | 44,196.000 | 366.000 | 357.000 |
| 96.000 | 1,057,405.000 | 365.000 | 364.000 |
| 672.000 | 7,291,267.000 | 359.000 | 359.000 |

For the baseline comparisons in the companion table, use the matched panel that also requires persistence and both seasonal naïve forecasts. The pairwise tests in this report cover the ten families on their shared observed support. They use a single fiscal year and do not establish transfer accuracy for ESCOM.

## Standardised computational benchmark

The benchmark uses the same Windows host and CPU-only interpreter for all families, with one worker operating at a time. Numerical libraries are limited to one thread and the saved estimator parameters are reused. The three scheduled issue timestamps were fixed by schedule index before benchmarking: 2024-05-30 06:00:00, 2024-10-27 12:00:00, 2025-03-26 18:00:00.

Each warm timing includes AI feature generation or statistical update plus forecasting for all 31 substations. Statistical states are resident at the immediately preceding scheduled issue and replay the same newly available readings on each repeat. Shared input arrays are resident and served without CSV input or network overhead. Cached Prophet objects are deserialized in the model-load phase. Tree and statistical adapters evaluate the requested prefix. LSTM and Transformer execute the fixed 672-step decoder and return the requested prefix. Every returned prefix was checked against the archived FY2025 predictions within the recorded tolerance. Two warm-ups and twelve timed requests at each issue give 36 observations per family and horizon. Horizon order rotates by issue.

The cold benchmark records a fresh process and one 672-step first result per family. For stateful models it catches up from the saved April 2024 endpoint. It includes Python and framework startup and loading the input fixture. Operating-system disk and local compiled-kernel caches were left in their normal state. First artifact loading and five subsequent artifact reads are reported separately. Peak RAM is the Windows process working-set high-water mark through the request phase. It includes resident inputs, imports and allocator overhead and is shared across a family's three horizon rows. CPU is process CPU time divided by wall time, scaled to one logical core. Size includes the supporting saved parameter, metadata and state files required for each family's 31-station deployment. It excludes application and environment binaries.

| family | Next hour median (ms) | Next day median (ms) | Next week median (ms) | Warm week P95 (ms) | Process peak (MiB) |
| --- | --- | --- | --- | --- | --- |
| ETS | 3.415 | 3.900 | 5.449 | 6.738 | 203.934 |
| ARIMA | 4.870 | 25.344 | 154.248 | 166.298 | 232.262 |
| SARIMA | 4.474 | 25.901 | 156.487 | 180.990 | 194.426 |
| SARIMAX | 58.465 | 84.056 | 252.380 | 331.643 | 200.332 |
| Prophet | 1,173.518 | 1,261.893 | 1,283.919 | 1,375.215 | 194.219 |
| Extra Trees | 116.681 | 137.985 | 279.635 | 373.348 | 200.281 |
| Random Forest | 122.513 | 135.911 | 249.069 | 331.116 | 195.586 |
| XGBoost | 114.003 | 144.368 | 286.209 | 350.774 | 183.715 |
| LSTM | 103.316 | 106.721 | 103.785 | 117.613 | 250.004 |
| Transformer | 104.557 | 103.546 | 102.109 | 109.451 | 250.059 |

![Warm latency](figures/runtime_warm_latency.png)
![Startup and memory](figures/runtime_startup_memory.png)

## Paired error inference

A negative difference means model A has lower loss. Both absolute and squared losses are reported, alongside relative loss change and, for squared loss, the corresponding RMSE difference. For each issue, the analysis retains the paired loss sums and the number of comparable points across every station and lead. Ratios of summed losses to total comparable points reproduce pooled MAE and MSE from the shared table. Millions of scored cells are represented by 359 to 366 issue clusters. Resampling an issue jointly retains cross-station dependence and within-path structure. The unit is the issued forecast; a target shared by different forecasts may recur on different issues.

The primary 95% confidence interval and two-sided p-value use 19,999 noncircular moving-block resamples of 14 consecutive issues. Seven and 28 issues are sensitivity settings. At approximately daily spacing, 14 issues span two weeks and exceed typical week-forecast overlap. Spacing varies due to the rotating issue hours, and the first anchor creates an extra issue. The blocks operate on issue order rather than a uniform time grid. Both the error-sum numerator and the point-count denominator are resampled together. The bootstrap distribution is centred to reduce finite-sample edge weighting. These are pointwise intervals. Holm p-values control the family of 270 tests across 45 model pairs, three horizons, and two losses for each method and setting. Only the 14-issue bootstrap is designated primary.

A secondary Diebold–Mariano-style test reports asymptotic normal inference using Bartlett HAC on the pooled ratio influence series. Lags are 7, 14, or 28 issue positions. The calculation assumes approximate stability and weak dependence of the loss differential. It is a sensitivity analysis because the schedule has variable time gaps and each response combines leads. A fixed-step small-sample correction tied to a single forecast lead is not applied. Any degenerate variance produces an unavailable result. Regime shifts, finite effective block counts, and forecast overlap beyond a selected block can affect both methods.

| horizon_steps | loss | pairs | holm_detections | both_practical_and_detected |
| --- | --- | --- | --- | --- |
| 4.000 | absolute_error | 45.000 | 41.000 | 38.000 |
| 4.000 | squared_error | 45.000 | 38.000 | 0.000 |
| 96.000 | absolute_error | 45.000 | 38.000 | 38.000 |
| 96.000 | squared_error | 45.000 | 37.000 | 0.000 |
| 672.000 | absolute_error | 45.000 | 38.000 | 38.000 |
| 672.000 | squared_error | 45.000 | 36.000 | 0.000 |

The descriptive 0.10 MW band represents the same absolute per-point MAE change for every family and horizon. It is an illustrative engineering reference, not an accepted operating tolerance, and is applied only to the absolute-loss interval. A Holm detection and a pointwise interval lying wholly beyond the band are reported separately. The percentages relative to comparator MAE and mean absolute demand support application-specific interpretation. For example, the table below fixes ETS and Extra Trees as reference families and shows their actual contrast.

| horizon_steps | difference_a_minus_b | difference_pct_of_b | primary_ci95_low | primary_ci95_high |
| --- | --- | --- | --- | --- |
| 4.000 | -0.429 | -35.493 | -0.508 | -0.348 |
| 96.000 | 2.149 | 134.846 | 2.001 | 2.294 |
| 672.000 | 2.255 | 115.392 | 2.133 | 2.373 |

| horizon_steps | pairs whose interval conclusion changed |
| --- | --- |
| 4.000 | 0.000 |
| 96.000 | 0.000 |
| 672.000 | 0.000 |

![Paired MAE differences](figures/paired_mae_matrix.png)
![Issue-block intervals](figures/paired_confidence_intervals.png)

## Engineering consistency

The station table includes each station's MAE rank and rank after scaling by its development mean absolute demand. Within a station that scaling is the same for all models. Monthly metrics use issue month. Peak and off-peak point metrics use target time in the source convention, with 16:00 to before 22:00 treated as peak. Peak magnitude and timing use complete curves in the common panel. Lead profiles compare the same held-out lead targets for all models. Coverage stays visible for each model and each shared horizon.

| horizon_steps | minimum_coverage | maximum_coverage | minimum_target_availability |
| --- | --- | --- | --- |
| 4.000 | 1.000 | 1.000 | 0.974 |
| 96.000 | 1.000 | 1.000 | 0.973 |
| 672.000 | 1.000 | 1.000 | 0.975 |

Development errors pool the scored original issue points. The hour and day each have three scoreable development origins because the June targets are unavailable, while the week has four. This is a small and differently distributed reference sample. The development-to-FY2025 gap is a descriptive transfer diagnostic, not evidence of a causal change or a precise out-of-year generalisation estimate.

![Station ranks](figures/station_mae_rank.png)
![Monthly MAE](figures/monthly_mae.png)
![Lead MAE](figures/lead_time_mae.png)
![Peak timing and magnitude](figures/peak_magnitude_timing.png)
![Peak and off-peak](figures/peak_off_peak_mae.png)
![Development and FY2025](figures/development_and_heldout.png)

## Exploratory engineering decision matrix

Raw measured inputs, metric directions, normalised values and scores per criterion are in the matrix. Linear min–max normalisation across ten models within each horizon gives 100 to the best observed component and 0 to the lowest. Identical component values receive 50. This is a relative scoring scale whose sensitivity depends on participating models and outliers.

- **Forecasting accuracy, 30%.** Equal mean of normalised shared MAE and RMSE.
- **Reliability and coverage, 15%.** Equal mean of observed-target coverage and availability over potential forecast cells.
- **Station consistency, 15%.** Equal mean of the station P90 and IQR of MAE scaled by the station's fixed mean absolute development demand.
- **Peak performance, 10%.** Equal mean of peak magnitude MAE and peak timing MAE on complete curves.
- **Temporal consistency, 10%.** Equal mean of monthly MAE P90 and monthly MAE IQR divided by its median. At least seven scheduled issues are required for a month to contribute. All months remain in the evidence table.
- **Computational efficiency, 10%.** Equal mean of warm P95 latency, process peak RAM, size and median subsequent artifact loading time.
- **Generalisation, 5%.** Positive relative MAE increase from the scoreable development origins to FY2025. Improvement is given the same floor as zero increase. This sparse reference proxy is omitted in one sensitivity scenario.
- **Deployment suitability, 5%.** Requires human engineering assessment. The column is blank. Integration, observability, maintainability, platform and dependency support, operational thresholds, and acceptance of the Prophet and state-update backends need review.

Conditional scores divide by the included weight rather than assigning a deployment score. The matrix gives the full proposed-score interval if that missing judgement lies anywhere from 0 to 100. Seven fixed scenarios and 2,000 Dirichlet weight draws per horizon explore the impact of different priorities. Rank frequencies reflect only those settings and observed metrics. Accuracy contributes to several criteria, so correlated criteria can amplify the same property. Scenario ranks are not a final decision.

| horizon_steps | distinct conditional rank-one families | families across weight scenarios |
| --- | --- | --- |
| 4.000 | 1.000 | SARIMAX |
| 96.000 | 1.000 | XGBoost |
| 672.000 | 1.000 | XGBoost |

![Exploratory weight sensitivity](figures/decision_weight_sensitivity.png)

## Reproduction and interpretation limits

Run the benchmark first and avoid running other analyses during it. Then run the paired analysis, engineering tables and report. All computation reads fixed model artifacts and preserved forecast evidence. See README.md and the SHA-256 verification manifest for evidence provenance. The study measures this host, workload and Ausgrid period. The warm benchmark excludes ingestion I/O, dashboard communication and concurrent external workloads. Peak monitoring and acceptable effect thresholds are engineering judgements for a later phase.

## Statistical references

- [Diebold and Mariano, Comparing Predictive Accuracy (1995)](https://doi.org/10.1080/07350015.1995.10524599)
- [Diebold, Comparing Predictive Accuracy Twenty Years Later (2012 working paper)](https://www.nber.org/papers/w18391)
- [Künsch, The Jackknife and the Bootstrap for General Stationary Observations (1989)](https://doi.org/10.1214/aos/1176347265)
- [Holm, A Simple Sequentially Rejective Multiple Test Procedure (1979)](https://www.jstor.org/stable/4615733)
