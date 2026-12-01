# Final development refit and endpoint inference

Read runs/final_refit_v1/MODEL_CARD.md first. The frozen specification is under that run. Normal Extra Trees is the primary day/week curve model; weighted Extra Trees is the peak-emphasis alternative. Hourly ETS uses the declared final development-selection procedure. FY2025 is unscored.

The complete project .venv is ready to use. From the project directory in PowerShell:

    & '.\.venv\Scripts\python.exe' -m unittest test_final_refit
    & '.\.venv\Scripts\python.exe' -u run_final_refit.py
    & '.\.venv\Scripts\python.exe' -u verify_final_refit.py
    & '.\.venv\Scripts\python.exe' forecast_final.py --output-name endpoint_repeat

run_final_refit.py reuses a completed run only when its frozen source specification matches. The training-only data class builds the same causal features through the development endpoint, then fits median/percentile references on the complete pre-cutoff prefix. It has no validation-score entry point. Prior model/data source files remain unchanged.

forecast_final.py reads saved models and past development observations only. The endpoint adapter rejects any issue time other than 2024-04-30 23:45. It writes demonstrations/<output-name> with five wide MW CSVs, three NPZ forecast arrays, history status, predicted-peak summaries and an explicit unscored manifest. All 31 endpoint histories are eligible. A new output name repeats the deterministic forecast without refitting.

The expected CSVs are next_hour_primary.csv, next_day_primary.csv, next_day_peak_emphasis.csv, next_week_primary.csv and next_week_peak_emphasis.csv. They contain forecast timestamps and one column per station. Forecasts are from the May 2024 dataset endpoint, not a current live data feed. The future actuals are not loaded or scored.

The model bundle includes fitted models, code, canonical development observations, frozen quality labels, references, indices, checks and demonstrations. The full project retains all older experiments and original publisher archives. The bundle can run endpoint inference without the original combined workbook or FY2025 observations. Use the exact packages in requirements-final-runtime.txt and the recorded Python environment.

To prepare the reserved evaluation, keep the primary/peak roles and pre-cutoff scales fixed, rebuild FY2025 by the confirmed station identities, and construct features from observations available at each issue time. Later issue dates can use history already observed, while models/scales remain frozen. Preserve the declared missing-data treatment and explain any source-quality sensitivity assumption. Do not select model settings using final-test scores.

The saved fold experiments and their performance evidence remain in tuning_v1 and peak_weighting_v2. The final fitting step adds no independent accuracy claim. Four additional named station identities remain necessary to expand the study from 31 to 35.

## Verified handover

The model archive passed per-file checksum verification. A separate extraction in `deployment/final_refit_v1_verified` reproduced all 47,740 forecast values exactly using its copied development inputs. `runs/final_refit_v1/portable_inference_check.json` records the model hashes and resolved input paths. The extracted copy is retained for use; its forecasts remain historical, unscored demonstrations.

`package_final_models.py` rebuilds the archive and verifies its contents. `check_final_model_bundle.py` documents the independent extraction check; it deliberately refuses to replace an existing deployment directory. To repeat that check, choose a fresh versioned check directory in that script before running it. The model and inference source files are frozen and must not be changed for a packaging check.
