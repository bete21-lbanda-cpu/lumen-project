from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.schemas.demand_reading import DemandReadingCreate
from app.services.demand_reading_service import DemandReadingService


router = APIRouter(
    prefix="/demand-readings",
    tags=["Demand Readings"]
)


@router.post("/")
def create_reading(
    reading: DemandReadingCreate,
    db: Session = Depends(get_db)
):

    try:

        return DemandReadingService.create_reading(
            db,
            reading
        )

    except ValueError as e:

        raise HTTPException(
            status_code=404,
            detail=str(e)
        )


@router.get("/")
def get_all_readings(
    db: Session = Depends(get_db)
):

    return DemandReadingService.get_all_readings(db)


@router.get("/feeder/{feeder_id}")
def get_feeder_readings(
    feeder_id: int,
    db: Session = Depends(get_db)
):

    return DemandReadingService.get_readings_by_feeder(
        db,
        feeder_id
    )


# ============================================================
# RAW DEMAND DATA
# ============================================================

@router.get("/raw")
def get_raw_readings(
    limit: int = Query(default=200, ge=1, le=1000),
    db: Session = Depends(get_db)
):

    return DemandReadingService.get_raw_readings(db, limit=limit)


@router.get("/{reading_id}")
def get_reading(
    reading_id: int,
    db: Session = Depends(get_db)
):

    reading = DemandReadingService.get_reading_by_id(
        db,
        reading_id
    )

    if reading is None:

        raise HTTPException(
            status_code=404,
            detail="Demand reading not found."
        )

    return reading


@router.delete("/{reading_id}")
def delete_reading(
    reading_id: int,
    db: Session = Depends(get_db)
):

    try:

        return DemandReadingService.delete_reading(
            db,
            reading_id
        )

    except ValueError as e:

        raise HTTPException(
            status_code=404,
            detail=str(e)
        )
