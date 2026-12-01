# LUMEN AI forecasting experiment

Five global models forecast individual demand curves for 31 Ausgrid substations. Run from this folder in PowerShell.

```powershell
& '.\.venv\Scripts\python.exe' -u runner.py all
```

Stages are audit, prepare, pilot, validate, final, test and report. A completed model and fold is reused when the checkpoint and prediction metadata exist. Use a fresh workspace for changes to model settings, features or data. The final test verifies frozen source and code hashes.

The isolated virtual environment uses the parent project's installed scientific stack and a locally installed CPU PyTorch wheel. Versions are in requirements.txt. To rebuild in a fresh Python 3.12 environment, install the non-Torch dependencies from that list and install the listed Torch CPU wheel from the official PyTorch CPU wheel index.

## Run a saved model

```powershell
& '.\.venv\Scripts\python.exe' inference.py --model extra_trees --input readings.csv --output forecast.csv
```

Supply a timestamp column and all 31 named station columns in MW. Keep a continuous 15-minute grid with at least 673 rows and use blank cells for unavailable readings. Apply any known quality quarantine to the supplied history before inference. The final input row is the issue time. Output contains 672 future quarter-hours and one column per station. The first 4 rows are the hourly curve and the first 96 are the daily curve. Blank predictions indicate insufficient historical observations.

Final fitted models and metadata live under models/. The per-model FY2025 NPZ archives contain arrays indexed by issue, lead and station. The target timestamp is issue plus lead times 15 minutes. Result CSVs provide scoring summaries, and PNG and SVG charts are in figures/.

After the independent test, run `verify_deployment.py` with the same Python executable to check the public inference function against the saved endpoint forecast for all five models. Run `export_pdf.py` after the report stage to build the PDF with ReportLab and Pillow.

See FEATURES.md for the exact input order and matching historical-reference rules. The audit, pilot and each validation fold retain their own results and risk signals.


## Comparative evidence handoff

All five AI families and their experimental evidence are retained. See COMPARISON_PROTOCOL.md for the shared scoring contract and comparison/evidence_manifest.json for the checksummed inventory. The active report documents results without a deployment recommendation.
