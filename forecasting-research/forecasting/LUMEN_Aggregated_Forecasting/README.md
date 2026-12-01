# LUMEN aggregated demand evidence

This is a bottom-up experiment on the original station forecasts. The target is the **combined recorded demand of the fixed 31 selected Ausgrid zone substations in MW**. See aggregated_forecasting_report.md for the electrical boundary limitations and measured results.

## Reproduce from the original saved experiments

Keep this directory next to LUMEN_AI_Forecasting, LUMEN_Statistical_Forecasting and LUMEN_Model_Comparison. From this directory run:

~~~powershell
$python = '..\LUMEN_AI_Forecasting\.venv\Scripts\python.exe'
& $python -B -u aggregate.py
& $python -B -u monday_demo.py
& $python -B -u visual_report.py
& $python -B -u make_notebook.py
& $python -B -u verify_and_package.py
~~~

The aggregation reads saved FY2025 and development forecast arrays. The Monday demonstration uses saved fitted parameters, accepted observations through the declared issue, and the existing inference modules if the necessary issue is absent. It never participates in the main FY2025 scoring when it is additional inference. No step fits a model.

Open LUMEN_Aggregated_Demand_Forecasting.ipynb with NumPy, pandas, and Matplotlib. The exact saved issue used in the portable notebook is included. Its core code cells can run from the extracted ZIP without the original experiment folders. The original source files are needed for full study reproduction.

## Deliverables

- tables/aggregated_model_metrics.csv contains both FY2025 scoring panels and all four development folds.
- tables/aggregated_horizon_metrics.csv is the primary FY2025 matched 13-member horizon table. Percentage improvement compares each row with the baseline on the same score support.
- tables/aggregated_monthly_metrics.csv groups by issue month. Coverage and peak summaries have their own tables.
- tables/individual_vs_aggregate_comparison.csv and tables/error_cancellation_analysis.csv use identical issue/lead rows for station and aggregate calculations.
- aggregated_forecast_predictions.npz, kept separately, contains arrays keyed by stage and horizon. The predictions, errors and forecast validity use model × issue × lead order. The actual and mask fields use issue × lead order. The model names, fixed station list, origins and lead labels are included.
- The ZIP contains the report, CSVs, notebook, concise demonstration inputs, reproducible scripts, integrity checks, and figures. No saved model artifacts or full original station forecast arrays are copied.

