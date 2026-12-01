from pydantic import BaseModel


class SubstationSummaryResponse(BaseModel):
    total: int
    active: int
    inactive: int