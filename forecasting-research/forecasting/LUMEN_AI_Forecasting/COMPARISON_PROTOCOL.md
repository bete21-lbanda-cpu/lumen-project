# AI evidence and shared scoring protocol

This folder preserves all five AI families for a separate comparative investigation. The historical frozen configuration and original reports under reports/archive are provenance. The archived reports contain earlier interpretations. The current technical report and this protocol govern the handoff. The configuration screen within each AI family occurred before FY2025. Family selection belongs to the future comparative study.

## Evidence inventory

- models/ contains the five final fitted artifacts with per-family configurations, feature and station mappings, training bounds, scalers, software versions, model hashes and reload status.
- results/pilot/ and results/validation/ contain all completed candidate forecasts, original actuals, training and inference timings, coverage, validation metrics, learning curves, and failure records. Checkpoints are under checkpoints/.
- results/independent_test/ contains original FY2025 predictions, actuals, error arrays, input availability implied by finite predictions, eligibility, baseline predictions, metrics and runtime measurements. Each archive uses issue, lead and station axes. These originals preserve the AI scoring protocol.
- configs/, requirements.txt, source code, raw source hashes, audit, logs, figures and technical reports provide reproduction context. comparison/evidence_manifest.json lists the paths, sizes and SHA-256 hashes of recorded evidence, including the canonical inputs and available legacy comparator.

## Alignment package

comparison/alignment/ contains one axes_masks_h{4,96,672}.npz per horizon. It has the exact issue timestamps, original source indices, station order, 15-minute lead offsets, target timestamp matrix and observed demand in MW. The FY2025 issue counts are 366, 365 and 359. Each horizon is the appropriate prefix of the 672-step AI predictions, trimmed to the original statistical schedule at the end of FY2025. Target timestamps follow the source's timezone-naive convention.

Demand and missingness in all five AI archives were checked against the statistical run. The legacy comparator stores actuals in float64 and the original AI archives use float32. The exporter checks exact equality after rounding to the original AI format. The comparison package retains the float64 observed values as the common scoring reference. The AI forecast and error files retain their original precision.

The legacy reserved run contains ETS for the hour and Extra Trees variants for day and week. Its schedule and quality masks are available here. Its prediction files do not supply five statistical families across all horizons. Complete ten-family comparable results require the separate statistical run's saved predictions. Current common masks in comparison/alignment intersect only the five AI prediction arrays.

## Common scoring

Use the same mask for every family in a panel. A point must have a finite observed actual and a finite prediction from every model included in that panel. Each model must encode unavailable or previously ineligible forecasts as NaN. Preserve originally missing and negative actuals.

- observed_points uses all jointly available observed points.
- complete_observed_curves requires every lead of the issue and station curve to be jointly available.
- complete_quality_curves adds the legacy repeat-quality target criterion. Legacy history eligibility is exported separately. An incoming model's eligible history is represented by the availability of its predictions.
- The all_ten_families panel intersects only the ten families. The all_families_plus_baselines panel also intersects the three shared baseline forecasts. Compute comparisons to baselines using the second panel.

MAE is mean absolute error, RMSE is root mean squared error, and bias is mean prediction minus actual, all in MW. WAPE is 100 times summed absolute error divided by summed absolute observed demand, when the denominator exceeds 0.000001 MW. MAPE uses only actuals greater than 0.000001 MW. Undefined estimates are blank. Metrics are emitted by station, issue month, horizon and mask cohort. Pooled metrics treat every scored issue, lead and station as one point. Equal-station metrics are the arithmetic mean of the corresponding station metrics with defined estimates, including the mean of station RMSEs. For availability reporting, divide either individually_available or scored_points by eligible_targets. The per-station results and pooled results include the counts. Issue months use issue timestamps, including the April 2024 endpoint.

June development hour and day actuals are unavailable. The validation exports preserve these origins and their zero observed-target coverage. Any future joint validation comparison also needs the five statistical families' saved forecasts for the four exact development origins and original target cells. Do not combine independent FY2025 results with development scores or assume equal station aggregation and pooled aggregation are interchangeable.

Peak scores use only issue and station curves with all leads included in the panel mask. Peak MAE is the mean absolute difference between predicted and observed curve maxima. Peak underforecast is the mean positive shortfall between those maxima. Peak timing MAE is the mean absolute difference between peak lead positions in hours, using the first occurrence when maxima tie. The pooled peak metrics give each complete curve equal weight, and equal-station peak metrics average defined station-level values.

## Generate ten-family outputs once available

Supply a directory with h4.npz, h96.npz and h672.npz. For each file copy the exact origins, stations and actual arrays from the corresponding alignment file. Add five arrays in issue-by-lead-by-station order named ets, arima, sarima, sarimax and prophet. Each prediction array has the same shape as actual. The importer validates keys, axes, actuals, shapes and model availability before scoring.

```powershell
& '.\.venv\Scripts\python.exe' export_comparison.py
& '.\.venv\Scripts\python.exe' export_comparison.py --statistical-dir 'C:\path\to\statistical_forecasts'
& '.\.venv\Scripts\python.exe' export_comparison.py --manifest-only
```

The second command saves the common mask and new shared-protocol CSV per horizon under comparison/ten_family. Configuration and rankings for the combined investigation are managed separately.
