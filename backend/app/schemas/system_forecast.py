from datetime import datetime

from pydantic import BaseModel, ConfigDict


class SystemForecastResponse(BaseModel):
    system_forecast_id: int
    forecast_time: datetime
    predicted_demand_mw: float
    model_version: str
    input_end_time: datetime
    generated_at: datetime

    model_config = ConfigDict(from_attributes=True)