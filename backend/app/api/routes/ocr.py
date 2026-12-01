"""
OCR API Routes
==============
Two endpoints:
  POST /api/ocr/read-meter   — receives image, returns MW reading
  GET  /api/ocr/readings     — returns reading history
"""

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from decimal import Decimal
import logging

from app.database.session import get_db
from app.ocr.ocr_processor import read_meter_from_bytes
from app.models.operational.demand_reading import DemandReading

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/ocr", tags=["OCR"])

# ── Default feeder_id for OCR readings ───────────────────────────
# Change this to match the correct feeder in your database
DEFAULT_FEEDER_ID = 13


@router.post("/read-meter")
async def read_meter(
    file      : UploadFile = File(...),
    feeder_id : int        = Query(default=DEFAULT_FEEDER_ID),
    db        : Session    = Depends(get_db)
):
    """
    Receives an image from the ESP32-CAM or a test upload,
    runs YOLO + OCR, saves to demand_reading table,
    and returns the result.
    """
    # Read uploaded image bytes
    image_bytes = await file.read()

    # Run the OCR pipeline
    result = read_meter_from_bytes(image_bytes)

    if not result["success"]:
        raise HTTPException(
            status_code=422,
            detail=result["message"]
        )

    mw_value   = result["mw_reading"]
    confidence = result["confidence"]
    timestamp  = datetime.now(timezone.utc)

    # Save to demand_reading table
    try:
        reading = DemandReading(
            feeder_id         = feeder_id,
            timestamp         = timestamp,
            demand_mw         = Decimal(str(mw_value)),
            source            = "esp32_ocr",
            confidence        = Decimal(str(round(confidence * 100, 2))),
            validation_status = "Accepted"
        )
        db.add(reading)
        db.commit()
        db.refresh(reading)
        logger.info(f"Saved OCR reading: {mw_value} MW at {timestamp}")

    except Exception as e:
        db.rollback()
        logger.error(f"Database save failed: {e}")
        raise HTTPException(
            status_code=500,
            detail=f"Reading obtained ({mw_value} MW) but database save failed: {e}"
        )

    return {
        "reading_id"  : reading.reading_id,
        "timestamp"   : timestamp.isoformat(),
        "feeder_id"   : feeder_id,
        "demand_mw"   : mw_value,
        "confidence"  : confidence,
        "source"      : "esp32_ocr",
        "status"      : "saved"
    }


@router.get("/readings")
def get_readings(
    feeder_id : int     = Query(default=DEFAULT_FEEDER_ID),
    limit     : int     = Query(default=100),
    db        : Session = Depends(get_db)
):
    """
    Returns recent OCR meter readings for the React dashboard.
    """
    readings = (
        db.query(DemandReading)
        .filter(
            DemandReading.source    == "esp32_ocr",
            DemandReading.feeder_id == feeder_id
        )
        .order_by(DemandReading.timestamp.desc())
        .limit(limit)
        .all()
    )

    return [
        {
            "reading_id" : r.reading_id,
            "timestamp"  : r.timestamp.isoformat(),
            "demand_mw"  : float(r.demand_mw),
            "confidence" : float(r.confidence),
        }
        for r in readings
    ]