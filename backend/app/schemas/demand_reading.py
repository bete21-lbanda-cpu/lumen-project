from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, Field


class DemandReadingCreate(BaseModel):
    feeder_id: int = Field(
        ...,
        gt=0
    )

    timestamp: datetime

    demand_mw: Decimal = Field(
        ...,
        ge=0
    )

    source: str = Field(
        ...,
        min_length=1,
        max_length=20
    )

    confidence: Decimal = Field(
        default=Decimal("100.00"),
        ge=0,
        le=100
    )