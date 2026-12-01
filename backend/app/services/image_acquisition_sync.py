"""Replicate completed Stage 2E evidence without mutating the local spool."""
from contextlib import closing
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from app.models.image_acquisition import image_acquisition
from app.models.reference.substation import Substation

CITY_SOUTH = "City South 132_11kV"


def utc_timestamp(value):
    stamp = datetime.fromisoformat(value)
    if stamp.utcoffset() is None:
        raise ValueError("Evidence timestamp lacks a UTC offset")
    return stamp.astimezone(timezone.utc)


def map_result(root, row, device_id, station_id):
    result = json.loads(row["result"])
    fields = {"acquisition_id": "id", "device_id": "device", "boot_id": "boot",
              "capture_sequence": "seq", "camera_frame_uptime_ms": "uptime",
              "server_received_utc": "received", "sha256": "digest", "status": "status"}
    if any(result[k] != row[v] for k, v in fields.items()):
        raise ValueError("Evidence result disagrees with its SQLite receipt")
    if result["source"] != "simulated_meter_lcd" or row["device"] != device_id:
        raise ValueError("Unknown capture source or camera")
    capture_id = UUID(row["id"])
    filename = capture_id.hex + ".jpg"
    image = root / filename
    if image.resolve().parent != root or result["image_filename"] != filename:
        raise ValueError("Unexpected JPEG evidence path")
    if sha256(image.read_bytes()).hexdigest() != row["digest"]:
        raise ValueError("JPEG evidence checksum mismatch")
    demand = result["demand_mw"]
    return dict(
        acquisition_id=capture_id, device_id=row["device"], boot_id=row["boot"],
        capture_sequence=row["seq"], camera_frame_uptime_ms=row["uptime"], substation_id=station_id,
        server_received_utc=utc_timestamp(row["received"]), completed_utc=utc_timestamp(result["completed_utc"]),
        acquisition_source="image_based", meter_context=result["source"], image_reference=filename,
        sha256=row["digest"], raw_ocr_text=result["raw_text"],
        demand_mw=Decimal(str(demand)) if demand is not None else None,
        ocr_confidence=result["confidence"], validation_status=row["status"],
        inference_ms=result["inference_ms"], processing_ms=result["server_elapsed_ms"],
        error_detail=result.get("error"),
    )


def store_result(engine, record):
    table = image_acquisition
    with engine.begin() as conn:
        wrote = conn.execute(insert(table).values(record).on_conflict_do_nothing()).rowcount
        if not wrote:
            saved = conn.execute(select(table).where(
                table.c.acquisition_id == record["acquisition_id"])).mappings().one_or_none()
            if saved is None or dict(saved) != record:
                raise ValueError("Conflicting acquisition UUID or camera capture identity")


def sync_completed(engine, root, device_id, after=0, limit=100):
    """Advance only past committed rows. A queued or failed row holds the cursor."""
    root = Path(root).resolve()
    with closing(sqlite3.connect((root / "acquisitions.sqlite3").as_uri() + "?mode=ro", uri=True)) as spool:
        spool.row_factory = sqlite3.Row
        rows = spool.execute(
            "SELECT rowid, id, device, boot, seq, uptime, received, digest, status, result "
            "FROM captures WHERE rowid > ? ORDER BY rowid LIMIT ?", (after, limit),
        ).fetchall()
    if not rows or rows[0]["status"] == "queued":
        return after
    with engine.connect() as conn:
        station = conn.execute(select(Substation.substation_id).where(
            Substation.name == CITY_SOUTH)).scalar_one()
    for row in rows:
        if row["status"] == "queued":
            break
        store_result(engine, map_result(root, row, device_id, station))
        after = row["rowid"]
    return after
