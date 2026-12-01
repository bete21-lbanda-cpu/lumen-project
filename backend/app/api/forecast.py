from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.forecast import ForecastCreate
from app.services.forecast_service import ForecastService


router = APIRouter(
    prefix="/forecasts",
    tags=["Forecasts"]
)


@router.post("/")
def create_forecast(
    forecast: ForecastCreate,
    db: Session = Depends(get_db)
):

    try:
        return ForecastService.create_forecast(
            db,
            forecast
        )

    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail=str(e)
        )


@router.get("/")
def get_all_forecasts(
    db: Session = Depends(get_db)
):

    return ForecastService.get_all_forecasts(db)


@router.get("/substation/{substation_id}")
def get_substation_forecasts(
    substation_id: int,
    db: Session = Depends(get_db)
):

    forecasts = (
        ForecastService.get_forecasts_by_substation(
            db,
            substation_id
        )
    )

    return forecasts


@router.get("/{forecast_id}")
def get_forecast(
    forecast_id: int,
    db: Session = Depends(get_db)
):

    forecast = ForecastService.get_forecast_by_id(
        db,
        forecast_id
    )

    if forecast is None:
        raise HTTPException(
            status_code=404,
            detail="Forecast not found."
        )

    return forecast


@router.delete("/{forecast_id}")
def delete_forecast(
    forecast_id: int,
    db: Session = Depends(get_db)
):

    try:
        return ForecastService.delete_forecast(
            db,
            forecast_id
        )

    except ValueError as e:
        raise HTTPException(
            status_code=404,
            detail=str(e)
        )