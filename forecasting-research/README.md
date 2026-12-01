# Supplementary forecasting research

This source snapshot includes the workflows for all ten model families, trained artifacts supplied with the transfer, and the archived evaluation. The live platform retains its separate forecast-integration directory.

- [FY2025 metrics export](FY2025_Forecasting_Evaluation_All_Models.csv) combines the final individual and aggregate tables at source precision. There are 30 individual rows and 39 aggregate rows, including nine baseline rows. Blank cells reflect unavailable or inapplicable source fields.
- [Reproduction procedure](docs/REPRODUCTION.md) and [dataset provenance](datasets/README.md) identify the required inputs and original layout. Obtain omitted raw inputs through an authorized channel.
- [Technical report](results/LUMEN_Forecasting_Technical_Report.md) describes the methods and final selection. The suites include training, validation, feature and data preparation code, statistical tests, peak and runtime results, figures and logs.

Joblib and PyTorch artifacts are archived model files. Load them only from a trusted copy in an isolated research environment. The operational code and model runtime were left unchanged.

## Omitted archive entries

- forecasting/LUMEN_Aggregated_Forecasting/figures/monday_frozen_forecasts.svg — demand-bearing source or trace
- forecasting/LUMEN_Aggregated_Forecasting/tables/aggregate_peak_events.csv — demand-bearing source or trace
- forecasting/LUMEN_Aggregated_Forecasting/tables/monday_demonstration_history.csv — demand-bearing source or trace
- forecasting/LUMEN_Aggregated_Forecasting/tables/monday_demonstration_predictions.csv — demand-bearing source or trace
- forecasting/source_reference/FY2023_identity_review.csv — demand-bearing source or trace
- results/figures/monday.svg — demand-bearing source or trace
- results/figures/aggregate_monthly.svg — identical figure at forecasting/LUMEN_Aggregated_Forecasting/figures/monthly_aggregate_mae.svg
- results/figures/aggregatepeaks.svg — identical figure at forecasting/LUMEN_Aggregated_Forecasting/figures/aggregate_peak_performance.svg
- results/figures/cancellation.svg — identical figure at forecasting/LUMEN_Aggregated_Forecasting/figures/error_cancellation.svg
- results/figures/decision.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/decision_weight_sensitivity.svg
- results/figures/lead.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/lead_time_mae.svg
- results/figures/monthly.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/monthly_mae.svg
- results/figures/peak.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/peak_off_peak_mae.svg
- results/figures/runtime.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/runtime_warm_latency.svg
- results/figures/runtime_startup.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/runtime_startup_memory.svg
- results/figures/significance.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/paired_confidence_intervals.svg
- results/figures/station.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/station_mae_rank.svg
- results/figures/station_development.svg — identical figure at forecasting/LUMEN_Model_Comparison/figures/development_and_heldout.svg

Identical files required at multiple script or manifest paths were retained. Git stores byte-identical file contents once.
