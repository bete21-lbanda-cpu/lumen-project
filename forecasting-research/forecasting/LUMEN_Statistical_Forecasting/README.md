# LUMEN statistical load forecasting

Separate, reproducible station-level experiment for ETS, ARIMA, SARIMA, SARIMAX and Prophet. The sibling AI archive supplies comparison axes and is read-only in this workflow.

## Environment and run

Run PowerShell from this directory with the isolated Python 3.12 executable.

~~~powershell
$env:TEMP = (Resolve-Path 'tmp').Path
$env:TMP = $env:TEMP
$env:MPLCONFIGDIR = $env:TEMP
& '.\.venv\Scripts\python.exe' -u src/run.py all
~~~

The environment uses the existing scientific packages through a local path file, and installs Prophet, CmdStanPy, Numba and their dependencies locally. Exact versions are in requirements.txt and configs/environment_hardware.json. A separate clean installation may install the recorded versions directly. The additive Prophet MAP fit uses SciPy and does not launch a Stan executable.

Individual runner commands are verify, prepare, diagnostic, pilot, validate, final, test, metrics, figures, export, report and all. Checkpoint JSON and prediction files resume per station and candidate. The normal runner retains a recorded failure as unavailable. Use --retry-failures only after documenting a fix on the same frozen specification, before test scoring. Final settings freeze in configs/statistical_model_configurations.json. A code or setting change requires a separately versioned run.

Run the development integrity check after the pilot and build endpoint states after final fits.

~~~powershell
& '.\.venv\Scripts\python.exe' tests/check_integrity.py
& '.\.venv\Scripts\python.exe' src/inference.py --build-states
~~~

## Standalone inference

Each fitted JSON file under models has a matching .state.json file. Both are portable with src/inference.py, src/stat_models.py, src/common.py and the pinned runtime. Produce one 672-step path from the fitted endpoint with the command below.

~~~powershell
& '.\.venv\Scripts\python.exe' src/inference.py --model models/ets/s00.json --output forecast.csv
~~~

Optionally supply --history with a CSV containing timestamp and demand_mw. The first timestamp must be exactly 15 minutes after the saved endpoint. Include each subsequent interval up to the issue, leaving unavailable observations blank. Timestamps follow the original timezone-naive source convention. Forecasting requires 168 observations in the trailing week. For 4- and 96-step output use the corresponding prefix. The API supports updating the saved state from the provided observations with fixed parameters. State creation uses only canonical development data, never FY2025 targets.

The statistical model configurations are estimated independently at each validation origin, then fit through 30 April 2024 and fixed. Independent test state replay uses observations through each issue. Models emit NaNs at unavailable issues, and the station checkpoints record why.

## Evidence and comparison
- reports/statistical_technical_report.md gives the methodology, results, figures and engineering limits.
- comparison/statistical_inputs contains h4.npz, h96.npz and h672.npz in the existing AI import schema.
- comparison/fy2025 contains the shared metrics and the individual, pairwise and ten-family masks.
- comparison/validation contains aligned predictions and masks for the four development origins.
- comparison/evidence_inventory.json indexes SHA-256 checksums and comparison/ai_integrity.json verifies the original AI inventory.
- COMPARISON_PROTOCOL.md documents scoring and availability rules.


After the metrics and report stages, run tests/check_final.py to verify rolled forecasts and masks. Run src/handoff.py to refresh the portable evidence and both integrity inventories.
