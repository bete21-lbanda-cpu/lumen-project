from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class ForecastCreate(BaseModel):
    substation_id: int = Field(
        ...,
        gt=0
    )

    forecast_time: datetime

    predicted_demand_mw: Decimal = Field(
        ...,
        ge=0
    )

    model_version: str = Field(
        ...,
        min_length=1,
        max_length=50
    )