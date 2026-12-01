"""Durable capture spool and independent OCR worker for one laptop."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
import os
import time

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ml.preprocessing.station_replay_adapter import CITY_SOUTH
from app.models.replay_acquisition import CaptureAttempt, ReplaySession, ReplayStationObservation
from app.ocr.template_reader_adapter import read_jpeg
from app.services.replay_foundation import STEP

IMAGE_ROOT = Path(os.getenv("REPLAY_IMAGE_ROOT", str(Path(__file__).resolve().parents[2] / "data" / "acquisition_images")))
MAX_IMAGE_BYTES = 2_000_000
MAX_PENDING = 500
MAX_RETRIES = 3


class QueueFull(Exception):
    pass


def record_capture(db: Session, session_id: str, sequence: int, jpeg: bytes,
                   captured_at: datetime, timing_verified: bool = False,
                   transition_ambiguous: bool = False,
                   image_root: Path = IMAGE_ROOT) -> CaptureAttempt:
    """Save bytes before OCR. Time identity is supplied by a trusted capture caller."""
    if not 0 < len(jpeg) <= MAX_IMAGE_BYTES:
        raise ValueError("Image exceeds 2 MB or is empty")
    if captured_at.tzinfo is None:
        raise ValueError("captured_at must include a timezone")
    session = db.get(ReplaySession, session_id)
    if session is None or not 0 <= sequence < session.next_sequence:
        raise ValueError("Unknown or not-yet-published source interval")
    source_time = session.start_timestamp + sequence * STEP
    if source_time > session.end_timestamp:
        raise ValueError("Source interval outside session")
    digest = sha256(jpeg).hexdigest()
    prior = db.execute(select(CaptureAttempt).where(
        CaptureAttempt.session_id == session_id,
        CaptureAttempt.source_sequence == sequence,
        CaptureAttempt.image_hash == digest).order_by(CaptureAttempt.id)).scalars().first()
    if prior:
        return prior
    pending = db.scalar(select(func.count()).select_from(CaptureAttempt).where(
        CaptureAttempt.validation_status.in_(["pending", "processing"]))) or 0
    if pending >= MAX_PENDING:
        raise QueueFull("OCR queue is full; capture was not accepted. Retry explicitly.")
    folder = image_root / session_id
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{sequence:06d}_{digest[:20]}.jpg"
    temporary = folder / f".{uuid4().hex}.part"
    with temporary.open("xb") as handle:
        handle.write(jpeg)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)
    status = "pending"
    if transition_ambiguous:
        timing_verified = False
    attempt = CaptureAttempt(
        session_id=session_id, source_sequence=sequence, station_name=CITY_SOUTH,
        observation_timestamp=source_time, captured_at=captured_at,
        ingested_at=datetime.now(timezone.utc), image_reference=str(path),
        image_hash=digest, acquisition_source="esp32_ocr",
        validation_status=status, timing_verified=timing_verified,
        rejection_reason="display_transition" if transition_ambiguous else None,
        processing_attempts=0)
    db.add(attempt)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        prior = db.execute(select(CaptureAttempt).where(
            CaptureAttempt.session_id == session_id,
            CaptureAttempt.source_sequence == sequence,
            CaptureAttempt.image_hash == digest)).scalar_one_or_none()
        if prior is not None:
            return prior
        raise
    db.refresh(attempt)
    return attempt


def recover_stale(db: Session, older_than_seconds: int = 120) -> int:
    """Return interrupted work to the persistent queue, bounded by retries."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=older_than_seconds)
    rows = db.execute(select(CaptureAttempt).where(
        CaptureAttempt.validation_status == "processing",
        CaptureAttempt.ocr_started_at < cutoff)).scalars().all()
    for row in rows:
        row.validation_status = "pending" if row.processing_attempts < MAX_RETRIES else "rejected"
        if row.validation_status == "rejected":
            row.rejection_reason = "ocr_retry_limit"
    db.commit()
    return len(rows)


def process_one(db: Session, reader=read_jpeg) -> CaptureAttempt | None:
    attempt = db.execute(select(CaptureAttempt).where(
        CaptureAttempt.validation_status == "pending").order_by(CaptureAttempt.id)
        .with_for_update(skip_locked=True)).scalars().first()
    if attempt is None:
        return None
    attempt.validation_status = "processing"
    attempt.processing_attempts += 1
    attempt.ocr_started_at = datetime.now(timezone.utc)
    attempt_id = attempt.id
    db.commit()
    attempt = db.get(CaptureAttempt, attempt_id)
    result = reader(Path(attempt.image_reference))
    attempt.ocr_completed_at = datetime.now(timezone.utc)
    attempt.reader_name = result.reader_name
    attempt.reader_version = result.reader_version
    attempt.raw_ocr_text = result.raw_text
    attempt.demand_mw = result.demand_mw
    if not result.success:
        attempt.rejection_reason = result.rejection_reason or "unreadable_display"
        attempt.validation_status = "pending" if attempt.rejection_reason == "ocr_processing_error" and attempt.processing_attempts < MAX_RETRIES else "rejected"
    elif not attempt.timing_verified:
        if attempt.rejection_reason == "display_transition":
            attempt.validation_status = "transition_ambiguous"
        else:
            attempt.validation_status = "timing_unverified"
            attempt.rejection_reason = "source_sequence_not_verified"
    else:
        existing = db.execute(select(ReplayStationObservation).where(
            ReplayStationObservation.session_id == attempt.session_id,
            ReplayStationObservation.source_sequence == attempt.source_sequence,
            ReplayStationObservation.station_name == CITY_SOUTH).with_for_update()).scalar_one_or_none()
        if existing is None:
            db.add(ReplayStationObservation(
                session_id=attempt.session_id, source_sequence=attempt.source_sequence,
                station_name=CITY_SOUTH, observation_timestamp=attempt.observation_timestamp,
                demand_mw=result.demand_mw, acquisition_source="esp32_ocr",
                validation_status="accepted", capture_attempt_id=attempt.id))
            attempt.validation_status = "accepted"
        elif float(existing.demand_mw) == result.demand_mw:
            attempt.validation_status = "duplicate"
            attempt.rejection_reason = "interval_already_accepted"
        else:
            attempt.validation_status = "rejected"
            attempt.rejection_reason = "conflicts_with_accepted_interval"
    try:
        db.commit()
    except IntegrityError:
        # Two distinct frames may finish concurrently for one source interval.
        db.rollback()
        attempt = db.get(CaptureAttempt, attempt_id)
        attempt.validation_status = "duplicate"
        attempt.rejection_reason = "interval_already_accepted"
        db.commit()
    db.refresh(attempt)
    return attempt


def run_ocr_worker(session_factory, poll_seconds: float = 0.5):
    while True:
        with session_factory() as db:
            recover_stale(db)
            item = process_one(db)
        if item is None:
            time.sleep(poll_seconds)
