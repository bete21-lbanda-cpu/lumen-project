# Dashboard integration guide

## Current connection status

The dashboard backend source was not located during the read-only inspection of the available Desktop project, Codex documents and Downloads. No backend framework, database table, deployment service, authentication scheme or existing route could be verified. The callable below defines the backend boundary. Route placement and ingestion mapping require a source review before rollout.

## Connect the backend

1. Extract the package to a path accessible to the backend runtime. Create the pinned Python 3.12 environment from README.md. Run the example and the integration tests first.
2. Add the extracted package root to the backend's Python import path or run the CLI with that root as the working directory. Use one long-lived adapter instance per worker if the backend runs Python, so fitted models can stay in memory.
3. Resolve each incoming ID to the exact entry in model_registry.json. Build the aligned timestamp and MW matrix, and clear any reading disallowed by the established quality rules. Reloads must use the same approved registry.
4. Call forecast_payload inside the existing authenticated backend path or an existing forecasting job. In a Python backend, a representative entry point is:

~~~python
from pathlib import Path
from lumen_forecast.adapter import ForecastAdapter
from lumen_forecast import ForecastInputError, ArtifactIntegrityError

adapter = ForecastAdapter(config=Path("C:/path/to/package/forecast_config.json"))

def generate_forecast(history_payload):
    return adapter.forecast_payload(history_payload)
~~~

Map ForecastInputError to the backend's invalid-request response. Treat ArtifactIntegrityError and unexpected compute failures as service errors. A valid request with insufficient input history returns an explicit unavailable or partial result. Avoid treating null as numeric zero. A non-Python backend may invoke the same CLI with a validated request JSON file:

~~~powershell
& '.\.venv\Scripts\python.exe' -B -m lumen_forecast --request request.json
~~~

Use process timeouts, nonzero exit codes, and a trusted model path. Use a persistent Python worker where available to avoid repeated startup and model loading.

## Input contract

| JSON field | Requirement |
|---|---|
| timestamps | Ordered source wall-clock strings with one row per 15-minute tick through the issue. The issue is the last row. Provide every tick and use null MW for a missing observation. |
| station_names | Exactly the 31 fitted names. Reordering is accepted and normalized to registry order. |
| demand_mw | Rows by timestamps and columns by supplied station_names. Each value is MW or null. Infinity is rejected. |
| accepted | Optional boolean matrix of the same shape. False removes a value from the model inputs. Accepted missing cells remain missing. |
| horizons | Optional subset of next_hour, next_day and next_week. The default is all three. |

For the global tree models, provide at least **673** aligned rows. The engine takes the last 673 and uses the verified feature schema, station scales, and station IDs. It retains lags, rolling aggregates, observation masks, lead, and calendar features from the original implementation.

The statistical models use one saved state per station at **30 April 2024 23:45** in the archived source clock. For a later issue, supply every quarter-hour tick from the next interval after that state through the issue. Leading pre-state rows may be included for the tree window. Statistical updates use the state and accepted post-state readings; original pre-state readings remain represented by the saved state. Corrections to pre-state data require a separately rebuilt and verified state. The current adapter replays the supplied post-state history on each call. A production checkpoint store would need its own design and validation.

Each station needs **at least 168 accepted readings in the latest 672 intervals**. Explicit null values preserve time alignment. Adjacent times must differ by 15 minutes. The historical timestamps are timezone-naive source-clock values. Any future live timezone and daylight-saving mapping must be decided in ingestion; the adapter makes no conversion.

## Response and fallback

- The top-level station_names field defines the matrix columns. Each forecast has its own target_timestamps and lead_quarter_hours for the rows.
- Read station_forecast_mw and station_forecast_valid for the individual view. Read aggregate_forecast_mw and aggregate_forecast_valid for the combined view.
- Read model, selection, primary_status, alternative_status, status and station_input_availability for labels and availability. Both views use one selected family for every row in the requested horizon.
- With fallback enabled, a primary lacking a complete 31-station path can switch only to a complete eligible alternative. The alternative is labelled explicitly. If the alternate is incomplete, eligible primary station results remain available and the aggregate is null. If the primary has no valid forecast and a complete eligible alternative is absent, that horizon is unavailable. Configuration can explicitly disable a family.
- Artifact hash mismatches are service errors. A rejected checksum never triggers fallback.
- A new forecast should be requested after accepted readings arrive. A 15-minute operational schedule is proposed. Historical validation used the saved issue schedule, and dashboard latency and reliability require end-to-end tests.

## Acceptance gates before operational deployment

Verify station mapping, acceptance flags, units, source-clock conversion, freshness, late readings, grid continuity, backlog replay, checkpointing, missing readings, timeouts, concurrence, error handling and both chart views. Verify the aggregate is withheld when one station is absent. Test a deliberate whole-family fallback and ensure its label reaches both views.

**SARIMAX implementation:** this is the preserved two-stage conditional estimate, with timestamp-derived regression terms and daily seasonal autoregressive residuals. It uses the documented sparse seasonal recursion and fixed parameters. It is a seasonal exogenous forecast, with estimation distinct from joint maximum likelihood.

**Weekly peaks:** XGBoost's held-out aggregate week curve MAE was 50.473 MW. On 94 complete matched peak curves, peak magnitude MAE was about 132.6 MW, timing MAE was about 55 hours and peak underprediction occurred in about 78.7% of curves. Use the weekly curve as a planning input. Precise timing or capacity alerts require separate validation.

**Roster and transfer:** the aggregate is the combined recorded demand of the fixed 31 selected Ausgrid substations. The package has no fitted state, scaling or identity for new stations. ESCOM use requires local measurement mapping, training and independent validation. The accepted research evidence supports a historical Ausgrid demonstration. Dashboard integration and live operation both require acceptance testing.

