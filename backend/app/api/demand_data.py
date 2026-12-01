from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.services.demand_data_service import DemandDataService
from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


router = APIRouter(
    prefix="/demand-data",
    tags=["Demand Data"]
)


@router.get("/page")
def get_demand_page(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    substation_id: Optional[int] = Query(default=None, gt=0),
    db: Session = Depends(get_db),
):
    """Bounded, read-only historical records for the dashboard."""
    query = (
        db.query(DemandReading, Feeder.feeder_name, Substation.name.label("substation_name"))
        .join(Feeder, DemandReading.feeder_id == Feeder.feeder_id)
        .join(Substation, Feeder.substation_id == Substation.substation_id)
    )
    if start_time is not None:
        query = query.filter(DemandReading.timestamp >= start_time)
    if end_time is not None:
        query = query.filter(DemandReading.timestamp <= end_time)
    if substation_id is not None:
        query = query.filter(Substation.substation_id == substation_id)
    rows = query.order_by(DemandReading.timestamp.desc(), DemandReading.reading_id.desc()).offset(offset).limit(limit + 1).all()
    return {
        "limit": limit,
        "offset": offset,
        "has_more": len(rows) > limit,
        "items": [
            {
                "reading_id": reading.reading_id,
                "timestamp": reading.timestamp,
                "demand_mw": float(reading.demand_mw),
                "source": reading.source,
                "confidence": float(reading.confidence),
                "validation_status": reading.validation_status,
                "feeder_name": feeder_name,
                "substation_name": substation_name,
            }
            for reading, feeder_name, substation_name in rows[:limit]
        ],
    }


@router.get("/raw")
def get_raw_demand_data(
    start_time: Optional[datetime] = Query(default=None),
    end_time: Optional[datetime] = Query(default=None),
    substation_id: Optional[int] = Query(
        default=None,
        gt=0
    ),
    db: Session = Depends(get_db)
):
    return DemandDataService.get_raw_readings(
        db=db,
        start_time=start_time,
        end_time=end_time,
        substation_id=substation_id
    )
