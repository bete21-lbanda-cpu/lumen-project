from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.forecast_input_service import (
    ForecastInputService
)


router = APIRouter(
    prefix="/forecast-inputs",
    tags=["Forecast Inputs"]
)


@router.get("/")
def get_forecast_inputs(
    db: Session = Depends(get_db)
):
    return ForecastInputService.get_all_inputs(db)