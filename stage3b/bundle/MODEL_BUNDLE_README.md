# Final development models and endpoint forecasts

Start with output/pdf/Final_Development_Models_and_Forecasts.pdf and runs/final_refit_v1/MODEL_CARD.md.

This archive includes fitted model files, station references, canonical development observations,
frozen quality labels, code, checks and five demonstration forecast CSVs. The forecasts are issued
at 2024-04-30 23:45 and cover the next hour, day and week. Future actuals are not loaded or scored.
FY2025 remains reserved. This is historical endpoint inference, not a current live feed.

Use Python 3.12 with the exact versions in requirements-final-runtime.txt. In the archive root:

    python forecast_final.py --output-name endpoint_repeat
    python verify_final_refit.py

The original project .venv can also run these commands from a separately extracted folder.
The current adapter supports the development endpoint only; rolling final evaluation needs a
prefix-only history adapter with frozen model scales. Read FINAL_REFIT_WORKFLOW.md before extending it.

Normal and peak-emphasis curves are separate point forecasts and can cross. The peak alternative
is not a prediction interval or guaranteed upper bound. Raw publisher archives and the complete earlier
CV forecast arrays remain in the full project, rather than this model handover package.

The included evidence files preserve the final candidate decision. All file checksums are listed
in model_bundle_manifest.json and the written archive is checked against them.
