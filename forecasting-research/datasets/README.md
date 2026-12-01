# Historical demand data

Download fiscal years 2020–2025 from [Ausgrid Distribution Zone Substation Data](https://www.ausgrid.com.au/about-us/about-ausgrid/research-data-sets/distribution-zone-substation-data). Ausgrid states that it retains copyright and intellectual property. The repository provides provenance, preparation scripts and derived evaluation summaries. Demand records, demo fixtures and full prediction archives are distributed separately only with authorisation.

Use `forecasting/source_reference/Ausgrid_FY2020_original.zip` through `Ausgrid_FY2025_original.zip`. Use the reported hashes in the archive provenance records to verify the exact version. The original builder also requires the legacy roster/time-axis fixture `forecasting/pilot_validation_v1/prepared_data_cache.npz`. Request this fixture from the team through an approved channel, or use the three exact prepared inputs below from the research archive:

- `forecasting/canonical_data_v3/prepared_data_cache.npz` for development from May 2019 through April 2024.
- `forecasting/quality_policy_v3/quality_registry.npz` for development quality masking.
- `forecasting/reserved_fy2025_v1/observations.npz` for May 2024 through April 2025.

Preserve publisher wall-clock quarter-hours. The canonical roster uses Strathfield South and Waverley in place of the misidentified workbook columns. Missing targets remain missing, exact repeated profiles are handled by the recorded quality policy, and the experiment archives distinguish observed and forecast availability. The integration demo expects `forecasting/integration/demo/historical_inputs.csv` and `reference_forecasts.npz` from the team's original portable package. Copy them only into a local working copy.
