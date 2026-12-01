"""Bounded 96-interval ESP32-S3 display command service.

State is process-local by design; it is a supervised hardware test harness and
does not write PostgreSQL or start the production replay.
"""
import os
import secrets
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

from fastapi import APIRouter, Header, HTTPException, Response
from pydantic import BaseModel, Field

DATASET_ID = "FY2025_CITY_SOUTH_20240501_96"
DATASET_CSV = Path(os.getenv("LUMEN_DEVICE_DATASET", r"C:\Users\bete2\Desktop\final year project\ESP32S3_LCD\meter_display_stage2b\fy2025_city_south_96.csv"))
DEVICE_KEY = os.getenv("LUMEN_DEVICE_KEY", "")
router = APIRouter(prefix="/api/device/display", tags=["bounded LCD hardware test"])
lock = Lock()
rows = []
pending = None
history = []
acknowledged = {}
last_sequence_by_session = {}


def _load():
    import csv
    global rows
    if not DATASET_CSV.is_file(): return
    with DATASET_CSV.open(newline="", encoding="utf-8") as stream:
        rows = list(csv.DictReader(stream))


_load()


def auth(key: str | None):
    if not DEVICE_KEY or not key or not secrets.compare_digest(key, DEVICE_KEY):
        raise HTTPException(401, "device authentication required")


def row_for(sequence: int, timestamp: str | None = None):
    if sequence < 0 or sequence >= len(rows): raise HTTPException(422, "sequence outside bounded dataset")
    row = rows[sequence]
    if timestamp is not None and timestamp != row["source_timestamp"]: raise HTTPException(422, "source timestamp does not match sequence")
    return row


class IssueCommand(BaseModel):
    sequence: int = Field(ge=0, lt=96)
    session_id: str = Field(min_length=1, max_length=100)


class Ack(BaseModel):
    session_id: str = Field(min_length=1, max_length=100)
    command_id: str = Field(min_length=1, max_length=120)
    dataset_id: str = Field(min_length=1, max_length=80)
    source_timestamp: str = Field(min_length=1, max_length=40)
    sequence: int = Field(ge=0, lt=96)
    displayed_mw: str = Field(min_length=1, max_length=20)
    boot_id: str = Field(min_length=1, max_length=100)
    render_counter: int = Field(ge=1)
    status: str = Field(min_length=1, max_length=30)


@router.get("/next", status_code=200)
def next_command(x_device_key: str | None = Header(default=None)):
    auth(x_device_key)
    with lock:
        if pending is None: return Response(status_code=204)
        return pending


@router.post("/ack")
def acknowledge(body: Ack, x_device_key: str | None = Header(default=None)):
    auth(x_device_key)
    with lock:
        prior = acknowledged.get(body.command_id)
        if prior is not None:
            identity = (prior["session_id"], prior["dataset_id"], prior["source_timestamp"], prior["sequence"], prior["displayed_mw"])
            incoming = (body.session_id, body.dataset_id, body.source_timestamp, body.sequence, body.displayed_mw)
            if identity == incoming:
                return prior
            raise HTTPException(409, "conflicting duplicate acknowledgement")
        if body.dataset_id != DATASET_ID: raise HTTPException(422, "dataset mismatch")
        source = row_for(body.sequence, body.source_timestamp)
        expected = f"{float(source['demand_mw']):.2f}"
        if body.session_id != pending["session_id"] or body.command_id != pending["command_id"]: raise HTTPException(409, "acknowledgement does not match pending command")
        if body.displayed_mw != expected: raise HTTPException(422, "displayed value does not match bounded source")
        result = {"status": "acknowledged", "acknowledged_at": datetime.now(timezone.utc).isoformat(), **body.model_dump()}
        history.append(result)
        acknowledged[body.command_id] = result
        last_sequence_by_session[body.session_id] = body.sequence
        globals()["pending"] = None
        return result


@router.post("/test/issue")
def issue(body: IssueCommand, x_device_key: str | None = Header(default=None)):
    auth(x_device_key)
    with lock:
        source = row_for(body.sequence)
        if pending is not None and pending["session_id"] == body.session_id and pending["sequence"] == body.sequence: return pending
        if pending is not None: raise HTTPException(409, "another command is pending")
        previous = last_sequence_by_session.get(body.session_id)
        if previous is not None and body.sequence <= previous:
            raise HTTPException(409, "stale sequence for session")
        command = {"dataset_id": DATASET_ID, "session_id": body.session_id, "command_id": secrets.token_urlsafe(18), "sequence": body.sequence, "source_timestamp": source["source_timestamp"], "expected_display_mw": f"{float(source['demand_mw']):.2f}", "issued_at": datetime.now(timezone.utc).isoformat()}
        globals()["pending"] = command
        return command


@router.get("/test/state")
def state(x_device_key: str | None = Header(default=None)):
    auth(x_device_key)
    with lock: return {"dataset_id": DATASET_ID, "pending": pending, "acknowledgements": history[-20:], "bounded_test": True}
