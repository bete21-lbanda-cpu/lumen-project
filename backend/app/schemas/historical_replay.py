from datetime import datetime

from pydantic import BaseModel, ConfigDict


class HistoricalReplayResponse(BaseModel):

    id: int

    source_timestamp: datetime

    demand_mw: float

    source: str

    is_replayed: bool

    replayed_at: datetime | None

    created_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )