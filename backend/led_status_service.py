
from datetime import datetime, timezone
from fastapi import FastAPI
from sqlalchemy import text
from app.database.session import SessionLocal

app = FastAPI(
    title="LUMEN LED Status Service",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)

STATION_ID = 11

# Provisional demonstration thresholds.
FRESH_SECONDS = 30
FAULT_SECONDS = 60
FAILURE_LIMIT = 3


def acquisition_status():
    try:
        with SessionLocal() as db:
            db.execute(text("SET TRANSACTION READ ONLY"))

            rows = db.execute(text("""
                SELECT
                    validation_status,
                    server_received_utc,
                    completed_utc
                FROM image_acquisition
                WHERE substation_id = :station_id
                ORDER BY server_received_utc DESC,
                         acquisition_id
                LIMIT 10
            """), {"station_id": STATION_ID}).mappings().all()

        if not rows:
            return {
                "status": "unknown",
                "led": "yellow",
                "blink": True,
                "reason": "No acquisition records"
            }

        now = datetime.now(timezone.utc)

        age = (
            now - rows[0]["completed_utc"]
        ).total_seconds()

        if age < 0:
            return {
                "status": "unknown",
                "led": "yellow",
                "blink": True,
                "reason": "Invalid acquisition timestamp"
            }

        age = round(age, 1)

        failures = 0

        for row in rows:
            if row["validation_status"] in (
                "rejected", "ocr_error"
            ):
                failures += 1
            else:
                break

        if age > FAULT_SECONDS:
            status = "fault"
            led = "red"
            reason = "Acquisition timeout"

        elif failures >= FAILURE_LIMIT:
            status = "fault"
            led = "red"
            reason = "Consecutive OCR failures"

        elif failures > 0:
            status = "warning"
            led = "yellow"
            reason = "Recent OCR failure"

        elif age > FRESH_SECONDS:
            status = "warning"
            led = "yellow"
            reason = "Acquisition overdue"

        elif rows[0]["validation_status"] == "accepted":
            status = "healthy"
            led = "green"
            reason = "Recent accepted OCR reading"

        else:
            status = "unknown"
            led = "yellow"
            reason = "Unrecognized acquisition state"

        return {
            "station": "City South",
            "status": status,
            "led": led,
            "blink": status == "unknown",
            "reason": reason,
            "age_seconds": age,
            "consecutive_failures": failures
        }

    except Exception:
        return {
            "status": "unknown",
            "led": "yellow",
            "blink": True,
            "reason": "Acquisition status unavailable"
        }


@app.get("/led-status")
def led_status():
    return acquisition_status()
