from typing import List

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.system_forecast import SystemForecast
from app.schemas.system_forecast import SystemForecastResponse


router = APIRouter(
    prefix="/system-forecasts",
    tags=["System Forecasts"],
)


@router.get(
    "/",
    response_model=List[SystemForecastResponse],
)
def get_system_forecasts(
    db: Session = Depends(get_db),
):
    forecasts = db.execute(
        select(SystemForecast)
        .order_by(SystemForecast.forecast_time.desc())
    ).scalars().all()

    return forecasts


@router.get(
    "/latest",
    response_model=SystemForecastResponse,
)
def get_latest_system_forecast(
    db: Session = Depends(get_db),
):
    forecast = db.execute(
        select(SystemForecast)
        .order_by(SystemForecast.forecast_time.desc())
        .limit(1)
    ).scalar_one_or_none()

    if forecast is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=404,
            detail="No system forecast available.",
        )

    return forecast