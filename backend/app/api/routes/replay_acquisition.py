"""Stage 1 control and capture API. Write routes require a current operator JWT."""
from datetime import datetime
from pathlib import Path

import jwt
from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.security import ALGORITHM, SECRET_KEY
from app.api.routes.auth import DEMO_SIGNING_KEY, local_demo_request
from app.database.session import get_db
from app.ml.preprocessing.station_replay_adapter import CITY_SOUTH
from app.models.user import User
from app.models.replay_acquisition import CaptureAttempt, ReplaySession, ReplayStationObservation
from app.services.acquisition_foundation import IMAGE_ROOT, MAX_IMAGE_BYTES, QueueFull, record_capture
from app.services.replay_foundation import STEP, create_session, history_before, load_source, set_status

router = APIRouter(prefix="/api/replay", tags=["Historical acquisition replay"])
bearer = HTTPBearer()


def operator(credentials: HTTPAuthorizationCredentials = Depends(bearer),
             db: Session = Depends(get_db)) -> User:
    try:
        claims = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        username = claims.get("sub")
        if claims.get("role") not in {"admin", "operator"} or not username:
            raise ValueError("invalid role")
        user = db.execute(select(User).where(User.username == username, User.is_active == True)).scalar_one_or_none()
        if user is None or user.role != claims["role"]:
            raise ValueError("unknown operator")
        return user
    except (jwt.PyJWTError, ValueError):
        raise HTTPException(status_code=401, detail="Valid operator token required")


def replay_reader(request: Request, credentials: HTTPAuthorizationCredentials = Depends(bearer),
                  db: Session = Depends(get_db)):
    if local_demo_request(request):
        try:
            claims = jwt.decode(credentials.credentials, DEMO_SIGNING_KEY, algorithms=["HS256"])
            if claims.get("sub") == "local-demo" and claims.get("role") == "demo_read_only":
                return None
        except jwt.PyJWTError:
            pass
    return operator(credentials, db)


class NewSession(BaseModel):
    start_timestamp: datetime
    end_timestamp: datetime
    wall_interval_seconds: int = 10
    mode: str = "dry_run"


def session_json(row: ReplaySession) -> dict:
    current = row.start_timestamp + (row.next_sequence - 1) * STEP if row.next_sequence else None
    return {"replay_session_id": row.session_id, "status": row.status, "mode": row.mode,
            "start_timestamp": row.start_timestamp, "end_timestamp": row.end_timestamp,
            "current_source_timestamp": current, "source_sequence": row.next_sequence - 1 if row.next_sequence else None,
            "next_sequence": row.next_sequence, "wall_interval_seconds": row.wall_interval_seconds,
            "last_advanced_at": row.last_advanced_at, "source_time_convention": "Ausgrid local wall-time labels, offset unspecified"}


@router.post("/sessions")
def start_session(body: NewSession, db: Session = Depends(get_db), user: User = Depends(operator)):
    try:
        row = create_session(db, load_source(), body.start_timestamp, body.end_timestamp,
                             body.wall_interval_seconds, body.mode)
        return session_json(row)
    except ValueError as exc:
        raise HTTPException(422, str(exc))


@router.get("/active")
def active(db: Session = Depends(get_db), user: User = Depends(replay_reader)):
    row = db.execute(select(ReplaySession).where(ReplaySession.status.in_(["running", "paused"]))
                     .order_by(ReplaySession.created_at.desc())).scalars().first()
    if row is None:
        row = db.execute(select(ReplaySession).order_by(ReplaySession.created_at.desc())).scalars().first()
    if row is None:
        return {"available": False, "message": "No replay session is active"}
    return {"available": True, **session_json(row), **_latest(db, row)}


@router.get("/sessions/{session_id}")
def session_state(session_id: str, db: Session = Depends(get_db), user: User = Depends(replay_reader)):
    row = db.get(ReplaySession, session_id)
    if row is None:
        raise HTTPException(404, "Session not found")
    return {**session_json(row), **_latest(db, row)}


@router.get("/latest-completed")
def latest_completed(db: Session = Depends(get_db), user: User = Depends(replay_reader)):
    row = db.execute(select(ReplaySession).where(ReplaySession.status == "completed")
                     .order_by(ReplaySession.created_at.desc())).scalars().first()
    if row is None:
        return {"available": False}
    return {"available": True, **session_json(row), **_latest(db, row)}


@router.get("/sessions/{session_id}/intervals/{sequence}")
def interval_state(session_id: str, sequence: int, db: Session = Depends(get_db),
                   user: User = Depends(replay_reader)):
    session = db.get(ReplaySession, session_id)
    if session is None or sequence < 0 or sequence >= session.next_sequence:
        raise HTTPException(404, "Published source interval not found")
    rows = db.execute(select(ReplayStationObservation).where(
        ReplayStationObservation.session_id == session_id,
        ReplayStationObservation.source_sequence == sequence)).scalars().all()
    latest = db.execute(select(CaptureAttempt).where(
        CaptureAttempt.session_id == session_id,
        CaptureAttempt.source_sequence == sequence).order_by(CaptureAttempt.id.desc())).scalars().first()
    city = next((r for r in rows if r.station_name == CITY_SOUTH), None)
    return {"replay_session_id": session_id, "source_sequence": sequence,
            "observation_timestamp": session.start_timestamp + sequence * STEP,
            "accepted_stations": sum(r.validation_status == "accepted" for r in rows),
            "missing_source_stations": [r.station_name for r in rows if r.validation_status == "missing_source"],
            "city_south_status": city.validation_status if city else "pending_or_missing",
            "latest_capture_status": latest.validation_status if latest else None,
            "latest_capture_id": latest.id if latest else None}


def _latest(db: Session, row: ReplaySession) -> dict:
    attempt = db.execute(select(CaptureAttempt).where(CaptureAttempt.session_id == row.session_id)
                         .order_by(CaptureAttempt.id.desc())).scalars().first()
    sequence = row.next_sequence - 1
    accepted = 0
    city_south = None
    if sequence >= 0:
        accepted = db.scalar(select(func.count()).select_from(ReplayStationObservation).where(
            ReplayStationObservation.session_id == row.session_id,
            ReplayStationObservation.source_sequence == sequence,
            ReplayStationObservation.validation_status == "accepted")) or 0
        city_south = db.execute(select(ReplayStationObservation).where(
            ReplayStationObservation.session_id == row.session_id,
            ReplayStationObservation.source_sequence == sequence,
            ReplayStationObservation.station_name == CITY_SOUTH)).scalar_one_or_none()
    latest = None
    if attempt:
        latency = (attempt.ingested_at - attempt.captured_at).total_seconds() if attempt.ingested_at and attempt.captured_at else None
        latest = {"id": attempt.id, "source_sequence": attempt.source_sequence,
                  "observation_timestamp": attempt.observation_timestamp,
                  "captured_at": attempt.captured_at, "ocr_started_at": attempt.ocr_started_at,
                  "ocr_completed_at": attempt.ocr_completed_at, "ingested_at": attempt.ingested_at,
                  "image_reference": f"/api/replay/captures/{attempt.id}/image",
                  "demand_mw": float(attempt.demand_mw) if attempt.demand_mw is not None else None,
                  "raw_ocr_text": attempt.raw_ocr_text, "validation_status": attempt.validation_status,
                  "rejection_reason": attempt.rejection_reason,
                  "timing_verified": attempt.timing_verified,
                  "capture_to_ingestion_seconds": latency}
    return {"current_interval": {"accepted_stations": accepted, "expected_stations": 31,
                                  "city_south_status": city_south.validation_status if city_south else "pending_or_missing"},
            "latest_capture": latest, "camera_status": row.camera_status,
            "camera_checked_at": row.camera_checked_at}


@router.post("/sessions/{session_id}/{action}")
def control(session_id: str, action: str, db: Session = Depends(get_db), user: User = Depends(operator)):
    if action not in {"pause", "resume", "stop"}:
        raise HTTPException(404, "Unknown action")
    try:
        return session_json(set_status(db, session_id, action))
    except ValueError as exc:
        raise HTTPException(409, str(exc))


@router.post("/sessions/{session_id}/captures/{sequence}")
async def capture(session_id: str, sequence: int, file: UploadFile = File(...),
                  captured_at: datetime = Form(...), timing_verified: bool = Form(False),
                  transition_ambiguous: bool = Form(False),
                  db: Session = Depends(get_db), user: User = Depends(operator)):
    session = db.get(ReplaySession, session_id)
    if session is None:
        raise HTTPException(404, "Session not found")
    if timing_verified and user.role != "admin" and session.mode != "dry_run":
        raise HTTPException(403, "Physical timing verification requires admin role")
    if file.content_type not in {"image/jpeg", "image/jpg"}:
        raise HTTPException(415, "JPEG required")
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "JPEG exceeds 2 MB")
    try:
        row = record_capture(db, session_id, sequence, data, captured_at,
                             timing_verified, transition_ambiguous, image_root=IMAGE_ROOT)
    except QueueFull as exc:
        raise HTTPException(429, str(exc))
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    return {"attempt_id": row.id, "status": row.validation_status,
            "source_sequence": row.source_sequence, "observation_timestamp": row.observation_timestamp,
            "image_reference": f"/api/replay/captures/{row.id}/image"}


@router.get("/captures/{attempt_id}/image")
def capture_image(attempt_id: int, db: Session = Depends(get_db), user: User = Depends(replay_reader)):
    attempt = db.get(CaptureAttempt, attempt_id)
    if attempt is None or not Path(attempt.image_reference).is_file():
        raise HTTPException(404, "Image unavailable")
    return FileResponse(attempt.image_reference, media_type="image/jpeg")
