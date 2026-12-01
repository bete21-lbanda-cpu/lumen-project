"""Read-only frozen forecast versus historical actual comparison endpoints."""
from datetime import timedelta
import json
import math
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.forecast_actual_comparison import (
    ObservationSourceError,
    build_aggregate_comparison,
    build_station_comparison,
    load_observation_source,
)
from app.api.routes.historical_forecast import (
    HORIZONS,
    aggregate_forecast,
    catalogue_ids,
    forecast_reader,
    frozen_station_names,
    loopback_only,
    predict_forecast,
    validate_request,
    worker,
)
from app.services.forecast_aggregation import STEPS

router = APIRouter(prefix="/api/forecast-comparison", tags=["Forecast versus historical actuals"])
SOURCE_PATH = Path(__file__).resolve().parents[3] / "data" / "source" / "observations.npz"


def _observation_source(stations: tuple[str, ...]):
    try:
        spec_path = worker.workspace / "stage3b" / "heldout" / "specification.json"
        specification = json.loads(spec_path.read_text(encoding="utf-8"))
        expected_digest = specification["fingerprint"]["observations_sha256"]
        if tuple(specification["station_names"]) != stations:
            raise ValueError("Frozen station manifest mismatch.")
        if not isinstance(expected_digest, str) or len(expected_digest) != 64:
            raise ValueError("Frozen observation fingerprint missing.")
        return load_observation_source(SOURCE_PATH, stations, expected_digest)
    except ObservationSourceError as exc:
        raise HTTPException(503, "Frozen historical observation source failed verification.") from exc
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Frozen historical observation contract unavailable.") from exc


def _validate_worker_metadata(result, stamp, horizon, variant):
    if not isinstance(result, dict):
        raise HTTPException(502, "Forecast worker returned an invalid response.")
    steps = STEPS[horizon]
    targets = [(stamp + timedelta(minutes=15 * lead)).isoformat() for lead in range(1, steps + 1)]
    expected = {
        "issue_timestamp": stamp.isoformat(), "horizon": horizon, "variant": variant,
        "unit": "MW", "model": "weekly-damped ETS" if horizon == "next_hour" else "Extra Trees",
        "model_version": "final_refit_v1", "target_timestamps": targets,
        "source_time_convention": "Ausgrid publisher-local quarter-hour labels, offset unspecified",
    }
    if result.get("model_version") == "stage4a":
        expected.update(model=result.get("model"), model_version="stage4a")
    if any(result.get(key) != value for key, value in expected.items()):
        raise HTTPException(502, "Forecast worker returned inconsistent comparison metadata.")
    return targets


@router.get("/historical", dependencies=[Depends(loopback_only), Depends(forecast_reader)])
def historical_comparison(
    response: Response,
    issue: Annotated[str, Query(pattern=r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:00$", max_length=19)],
    horizon: Literal["hour", "day", "week"],
    variant: Literal["primary", "peak_emphasis"] = "primary",
    scope: Literal["station", "aggregate"] = "station",
    station_id: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None,
    station_name: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    reveal_steps: Annotated[int, Query(ge=0, le=672)] = 0,
    db: Session = Depends(get_db),
):
    """Forecast first, then expose only the explicitly requested leading actual prefix."""
    stamp = validate_request(issue, horizon, variant)
    steps = STEPS[HORIZONS[horizon]]
    if reveal_steps > steps:
        raise HTTPException(422, "reveal_steps cannot exceed the selected forecast horizon.")
    stations = tuple(frozen_station_names())

    if scope == "aggregate":
        if station_id is not None or station_name is not None:
            raise HTTPException(422, "Aggregate comparison does not accept a station selector.")
        forecast_result = predict_forecast(db, stamp, horizon, variant, None)
        if not isinstance(forecast_result, dict):
            raise HTTPException(502, "Forecast worker returned an invalid response.")
        try:
            prediction = aggregate_forecast(forecast_result, list(stations), stamp, HORIZONS[horizon], variant)
        except (KeyError, TypeError, ValueError, OverflowError) as exc:
            raise HTTPException(502, "Forecast worker returned inconsistent aggregate inputs.") from exc
        targets = prediction["target_timestamps"]
        forecast_values = prediction["predicted_mw"]
        forecast_eligible = prediction["valid_station_count"]
        comparison_scope = "aggregate"
        model = prediction["model"]
        model_version = prediction["model_version"]
        forecast_coverage = {
            "eligible_station_count": prediction["valid_station_count"],
            "required_station_count": 31,
            "status": prediction["status"],
            "unavailable_stations": prediction["unavailable_stations"],
        }
    else:
        if station_id is not None and station_name is not None:
            raise HTTPException(422, "Choose either station_id or station_name.")
        if station_id is None and station_name is None:
            raise HTTPException(422, "Individual comparison requires station_id or station_name.")
        if station_id is not None:
            catalogue = catalogue_ids(db)
            station_name = next((name for name, ident in catalogue.items() if ident == station_id), None)
            if station_name is None:
                raise HTTPException(404, "Unknown substation ID.")
        if station_name not in stations:
            raise HTTPException(422, "Station name must exactly match the frozen model inventory.")

        forecast_result = predict_forecast(db, stamp, horizon, variant, station_name)
        targets = _validate_worker_metadata(forecast_result, stamp, HORIZONS[horizon], variant)
        rows = forecast_result.get("stations")
        if not isinstance(rows, list) or len(rows) != 1 or not isinstance(rows[0], dict):
            raise HTTPException(502, "Forecast worker returned an unexpected station identity.")
        row = rows[0]
        if row.get("station") != station_name:
            raise HTTPException(502, "Forecast worker returned an unexpected station identity.")
        eligible = row.get("eligible")
        observed_issue = row.get("observed_issue")
        usable_steps = row.get("usable_steps")
        required_steps = row.get("required_steps")
        values = row.get("predicted_mw")
        stage4 = forecast_result.get("model_version") == "stage4a"
        if (type(eligible) is not bool or type(observed_issue) is not bool or type(usable_steps) is not int
                or required_steps != (168 if stage4 else 672) or not 0 <= usable_steps <= 672
                or (eligible and (not observed_issue or usable_steps < 168) if stage4 else eligible != (observed_issue and usable_steps == 672))
                or not isinstance(values, list) or len(values) != steps):
            raise HTTPException(502, "Forecast worker returned invalid station coverage.")
        if eligible:
            if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
                raise HTTPException(502, "Forecast worker returned non-finite station forecasts.")
        elif any(value is not None for value in values):
            raise HTTPException(502, "Ineligible station unexpectedly has forecast values.")
        forecast_values = values
        forecast_eligible = int(eligible)
        comparison_scope = "station"
        model = forecast_result["model"]
        model_version = forecast_result["model_version"]
        forecast_coverage = {
            "eligible": eligible, "observed_issue": observed_issue,
            "usable_steps": usable_steps, "required_steps": required_steps,
            "status": "available" if eligible else (
                "missing_issue_observation" if not observed_issue else "insufficient_usable_history"
            ),
        }

    # Future observations are opened only after the forecast response is validated.
    source = _observation_source(stations)
    try:
        if comparison_scope == "station":
            detail = build_station_comparison(source, station_name, targets, forecast_values, reveal_steps)
        else:
            detail = build_aggregate_comparison(
                source, stations, targets, forecast_values, forecast_eligible, reveal_steps
            )
    except ObservationSourceError as exc:
        raise HTTPException(502, "Forecast and actual data could not be aligned safely.") from exc

    response.headers["Cache-Control"] = "no-store"
    return {
        "issue_timestamp": stamp.isoformat(), "horizon": horizon, "variant": variant,
        "model": model, "model_version": model_version, "unit": "MW",
        **{k: forecast_result[k] for k in ("requested_model", "selection") if k in forecast_result},
        "source_time_convention": "Ausgrid publisher-local quarter-hour labels, offset unspecified",
        "scope": detail["scope"], "comparison_scope": comparison_scope,
        "station_name": detail.get("station_name"), "station_coverage": forecast_coverage,
        "actual_source": {
            "dataset": "FY2025 frozen 31-station source observation matrix",
            "file": "backend/data/source/observations.npz", "quality_policy": "quality_v3",
            "quality_rule": (
                "Original finite readings are retained unless included in a >=96-step exact-repeat "
                "block at lag 96 or 672; signed values and zero are retained. This is retrospective "
                "source screening, not independent physical-meter verification."
            ),
            "independent_physical_validation": False,
        },
        "reveal": {
            "revealed_steps": reveal_steps, "total_steps": steps,
            "semantics": "Only the first reveal_steps target intervals include actual observations; "
                         "this is a presentation progression control, not a secrecy boundary.",
        },
        "forecast_coverage": forecast_coverage,
        "actual_quality_counts": detail["actual_quality_counts"],
        "metrics": detail["metrics"], "points": detail["points"],
    }
