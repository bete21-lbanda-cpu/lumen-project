# LUMEN forecasting integration

Portable, CPU-based inference for the 31 Ausgrid stations in model_registry.json. It uses the approved trained artifacts and includes a historical demonstration. It is independent of the original research folders, the LUMEN database, and the dashboard process.

| Request | Quarter-hour points | Primary | Alternative |
|---|---:|---|---|
| next_hour | 4 | SARIMAX | ETS |
| next_day | 96 | XGBoost | Random Forest |
| next_week | 672 | XGBoost | Extra Trees |

## Install and run a historical forecast

Use 64-bit Python 3.12. The verification report records the measured environment. The following commands run from the folder containing this README.

~~~powershell
py -3.12 -m venv .venv
& '.\.venv\Scripts\python.exe' -m pip install -r requirements.txt
& '.\.venv\Scripts\python.exe' -B -m lumen_forecast --history demo/historical_inputs.csv --issue '2024-05-30 06:00:00' --output historical_forecast.json
~~~

Use an unused output filename. Omit --output to send strict JSON to stdout. Repeat --horizon next_hour, --horizon next_day, or --horizon next_week to request a subset. The issue timestamps in the example use the archived source clock.

The output includes station forecast and validity matrices, one aggregate value and validity flag per lead, explicit model selection, source clock issue and target times, and observed input counts per station. Missing values are represented as JSON null.

~~~
lumen_forecast/      Adapter, forecast engine, aggregation and namespaced inference
original_verified/  Byte-identical research inference sources
models/             Five fitted families, including 62 statistical state files
demo/               Historical CSV and saved reference paths for two archived issues
evidence/           Verified results, model provenance and environment details
tests/              Standalone integration tests
~~~

Run the tests with the command below from an extracted copy. The integrity test briefly appends and restores a byte to a copied state file, so it needs a writable, disposable copy.

~~~powershell
& '.\.venv\Scripts\python.exe' -B -m unittest discover -s tests -v
~~~

Edit a copy of forecast_config.json and pass --config to use a different approved routing at runtime. Restart the Python adapter when changing configuration. The supplied manifest describes the unedited release. Load artifacts only from a trusted archive. The Random Forest and Extra Trees Joblib formats deserialize Python objects.

See INTEGRATION_GUIDE.md for the backend call, the input contract, fallback behavior, and known limitations. build_assets.py and verify_release.py document package production. Runtime use and the bundled tests do not need those scripts or access to the research workspaces.

