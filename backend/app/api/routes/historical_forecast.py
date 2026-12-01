"""Read-only operator endpoint for frozen historical forecasts."""
from datetime import datetime
import json
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.auth import is_forecast_presentation_token
from app.api.routes.replay_acquisition import bearer, operator
from app.database.session import get_db
from app.models.reference.substation import Substation
from app.services.forecast_aggregation import aggregate_forecast
from app.services.forecast_worker import ForecastInputError, ForecastWorker, WorkerBusy, WorkerTimedOut, WorkerUnavailable

router = APIRouter(prefix="/api/forecast-inference", tags=["Frozen forecast inference"])
worker = ForecastWorker()
HORIZONS = {"hour": "next_hour", "day": "next_day", "week": "next_week"}
FIRST_ISSUE = datetime(2024, 4, 30, 23, 45)
LAST_ISSUE = datetime(2025, 4, 30, 23, 45)


def catalogue_ids(db):
    return dict(db.execute(select(Substation.name, Substation.substation_id)).all())


def loopback_only(request: Request):
    # The prototype's shared operator JWT setup is intended for local LUMEN.
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "Historical forecast inference is available on loopback only.")


def forecast_reader(request: Request, credentials: HTTPAuthorizationCredentials = Depends(bearer),
                    db: Session = Depends(get_db)):
    if not is_forecast_presentation_token(request, credentials.credentials):
        operator(credentials, db)


def frozen_station_names():
    try:
        spec = worker.workspace / "stage3b/heldout/specification.json"
        names = json.loads(spec.read_text(encoding="utf-8"))["station_names"]
        if not isinstance(names, list) or len(names) != 31 or not all(isinstance(name, str) and name for name in names) or len(set(names)) != 31:
            raise ValueError("Invalid station inventory")
    except (OSError, KeyError, TypeError, ValueError) as exc:
        raise HTTPException(503, "Frozen forecast catalogue unavailable.") from exc
    return names


@router.get("/catalogue", dependencies=[Depends(loopback_only), Depends(forecast_reader)])
def catalogue(response: Response, db: Session = Depends(get_db)):
    names = frozen_station_names()
    ids = catalogue_ids(db)
    response.headers["Cache-Control"] = "no-store"
    return {"stations": [{"station_name": name, "station_id": ids.get(name)} for name in names],
            "first_issue": FIRST_ISSUE.isoformat(), "last_issue": LAST_ISSUE.isoformat(),
            "step_minutes": 15}


def validate_request(issue, horizon, variant):
    try:
        stamp = datetime.fromisoformat(issue)
        if stamp.minute % 15 or not FIRST_ISSUE <= stamp <= LAST_ISSUE:
            raise ValueError
    except ValueError:
        raise HTTPException(422, "Use an in-range Ausgrid publisher-local quarter-hour without an offset.") from None
    if horizon == "hour" and variant != "primary":
        raise HTTPException(422, "Next-hour ETS supports only the primary variant.")
    return stamp


def predict_forecast(db, stamp, horizon, variant, station):
    # Auth and catalogue are read-only. Do not hold the DB connection during inference.
    db.rollback()
    try:
        return worker.predict(stamp.isoformat(), HORIZONS[horizon], variant, station)
    except ForecastInputError as exc:
        raise HTTPException(422, str(exc)) from exc
    except WorkerBusy as exc:
        raise HTTPException(503, str(exc), headers={"Retry-After": "3"}) from exc
    except WorkerTimedOut as exc:
        raise HTTPException(504, str(exc)) from exc
    except WorkerUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


@router.get("/historical", dependencies=[Depends(loopback_only), Depends(forecast_reader)])
def historical(
    response: Response,
    issue: Annotated[str, Query(pattern=r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:00$", max_length=19)],
    horizon: Literal["hour", "day", "week"],
    variant: Literal["primary", "peak_emphasis"] = "primary",
    station_id: Annotated[int | None, Query(ge=1, le=2_147_483_647)] = None,
    station_name: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    db: Session = Depends(get_db),
):
    """Generate historical MW forecasts without writing records."""
    stamp = validate_request(issue, horizon, variant)

    if station_id is not None and station_name is not None:
        raise HTTPException(422, "Choose either station_id or station_name.")
    catalogue = catalogue_ids(db)
    station = station_name
    if station_id is not None:
        station = next((name for name, ident in catalogue.items() if ident == station_id), None)
        if station is None:
            raise HTTPException(404, "Unknown substation ID.")
    result = predict_forecast(db, stamp, horizon, variant, station)

    for row in result["stations"]:
        ident = catalogue.get(row["station"])
        row["station_id"] = ident
        row["catalogue_mapped"] = ident is not None
        row["station_name"] = row.pop("station")
        row["status"] = ("available" if row["eligible"] else
                         "missing_issue_observation" if not row["observed_issue"] else "insufficient_usable_history")
    result["status"] = ("unavailable" if result["valid_station_count"] == 0 else
                        "partial" if result["unavailable_station_count"] else "complete")
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/historical-aggregate", dependencies=[Depends(loopback_only), Depends(forecast_reader)])
def historical_aggregate(
    response: Response,
    issue: Annotated[str, Query(pattern=r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:00$", max_length=19)],
    horizon: Literal["hour", "day", "week"],
    variant: Literal["primary", "peak_emphasis"] = "primary",
    db: Session = Depends(get_db),
):
    """Sum the frozen 31-station scope only when all stations are eligible."""
    stamp = validate_request(issue, horizon, variant)
    stations = frozen_station_names()
    result = predict_forecast(db, stamp, horizon, variant, None)
    try:
        payload = aggregate_forecast(result, stations, stamp, HORIZONS[horizon], variant)
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise HTTPException(502, "Forecast worker returned inconsistent aggregate inputs.") from exc
    response.headers["Cache-Control"] = "no-store"
    return payload
