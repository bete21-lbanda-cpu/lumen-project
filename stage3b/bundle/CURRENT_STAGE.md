# Current stage: final development models and endpoint forecasts

The completed, independently verified run is `runs/final_refit_v1`. Start with `FINAL_REFIT_WORKFLOW.md`, `runs/final_refit_v1/MODEL_CARD.md` and `output/pdf/Final_Development_Models_and_Forecasts.pdf`. Earlier fold models remain evaluation checkpoints; this run contains the selected development refits.

Frozen roles before the reserved FY2025 evaluation:

- Next hour: per-station ETS, weekly seasonality (672 quarter-hours) with damped trend, chosen by the declared final development selection procedure.
- Next day and next week: normal-training Extra Trees as the primary full-curve forecast.
- Next day and next week: high-demand-weighted Extra Trees as a separate peak-emphasis alternative, with multiplier 4 and equal total station weight. This alternative can cross the primary curve and is not an upper confidence bound.

All references and model fitting use observations strictly before 2024-05-01. Tree fitting samples 19,995 station-balanced point examples per horizon from the full development period; it does not fit every possible station/origin/lead pair. ETS uses recent eligible clean histories. Final fitting adds no independent accuracy claim. All previous model/data source hashes remain unchanged.

The endpoint demonstration is issued at 2024-04-30 23:45. All 31 stations have eligible histories. Five CSVs contain 47,740 forecast values across 4, 96 and 672 quarter-hour steps, covering the next hour, day and week. These are historical May 2024 forecasts. No future actual targets were loaded or scored, and FY2025 remains reserved.

Eleven new tests passed. Independent verification checked all demonstration CSV values, training cutoffs, station weights, saved-model reloads and ETS reference predictions. A separately extracted deployment copy reproduced every forecast array exactly using copied models and data. Evidence is in `verification_report.json`, `portable_inference_check.json` and `pdf_visual_review.json` under this run. The five-page PDF passed visual review.

Handover: `final_refit_v1_model_bundle.zip` includes fitted models, required code, runtime versions, canonical development inputs, quality labels, checks and demonstration outputs. Its per-file checksums are verified. `deployment/final_refit_v1_verified` is the retained, tested deployment copy. The bundle needs no original combined workbook or FY2025 archive for endpoint inference. The present forecast adapter accepts only the development endpoint; it is not a current live-data service.

The study contains 31 corrected station identities, including Strathfield South 132/11 kV and Waverley 132/11 kV. Four additional named identities would be required to reach 35. Long gaps remain missing, repeat quarantine remains an unverified retrospective sensitivity assumption, and exceptional source peaks remain physically unconfirmed. These limitations carry forward to the final evaluation.

Next: rebuild the reserved FY2025 series by confirmed source identities and implement a prefix-only rolling forecast adapter with these frozen roles, model files and pre-cutoff scales. Evaluate the reserved period once without tuning on its results. Report eligibility, usual curve error and peak-demand performance separately.
