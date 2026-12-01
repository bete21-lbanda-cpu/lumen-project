"""Persistent FY2025 clock. No OCR call occurs on the clock path."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import uuid4

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ml.preprocessing.station_replay_adapter import CITY_SOUTH, HISTORICAL_STATIONS, MODEL_STATION_ORDER, load_replay_source
from app.models.replay_acquisition import ReplaySession, ReplayStationObservation

SOURCE_CSV = Path(__file__).resolve().parents[2] / "data" / "processed" / "fy2025_replay_31_station.csv"
STEP = timedelta(minutes=15)
SOURCE_TIME_CONVENTION = "Ausgrid publisher local wall-time labels; timezone offset not encoded in the FY2025 source"
RECOMMENDED_START = datetime(2024, 5, 15)


def load_source(path: Path = SOURCE_CSV) -> pd.DataFrame:
    frame = load_replay_source(path)
    if list(frame.columns) != ["timestamp", *MODEL_STATION_ORDER]:
        raise ValueError("Canonical station order mismatch")
    if not frame["timestamp"].diff().iloc[1:].eq(STEP).all():
        raise ValueError("Source is not a continuous 15-minute grid")
    return frame.set_index("timestamp", drop=False)


def history_before(source: pd.DataFrame, start: datetime, intervals: int = 672) -> pd.DataFrame:
    """Read authentic pre-boundary history, including City South; never fill later OCR gaps."""
    if intervals < 672:
        raise ValueError("Stage 1 requires at least 672 pre-boundary intervals")
    expected = pd.date_range(end=pd.Timestamp(start) - STEP, periods=intervals, freq="15min")
    if not expected.isin(source.index).all():
        raise ValueError("Insufficient authentic pre-boundary source history")
    result = source.loc[expected, ["timestamp", *MODEL_STATION_ORDER]].copy()
    if len(result) != intervals:
        raise ValueError("History length mismatch")
    return result


def create_session(db: Session, source: pd.DataFrame, start: datetime, end: datetime,
                   wall_interval_seconds: int = 10, mode: str = "dry_run") -> ReplaySession:
    if start.tzinfo or end.tzinfo or start > end or wall_interval_seconds < 1:
        raise ValueError("Use ordered, naive Ausgrid source-time labels and positive replay interval")
    if start not in source.index or end not in source.index:
        raise ValueError("Start/end must be exact FY2025 source intervals")
    if mode not in {"dry_run", "simulated_scada"}:
        raise ValueError("Unknown replay mode")
    history_before(source, start)
    active = db.execute(select(ReplaySession).where(
        ReplaySession.status.in_(["running", "paused"])).with_for_update()).scalars().all()
    for previous in active:
        if (previous.dataset_id == "FY2025" and previous.start_timestamp == start
                and previous.end_timestamp == end and previous.wall_interval_seconds == wall_interval_seconds
                and previous.mode == mode):
            return previous
    if active:
        raise ValueError("Stop the existing active replay session before creating another")
    row = ReplaySession(session_id=str(uuid4()), dataset_id="FY2025", start_timestamp=start,
                        end_timestamp=end, wall_interval_seconds=wall_interval_seconds,
                        next_sequence=0, status="paused", mode=mode,
                        camera_status="unverified_no_heartbeat")
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def set_status(db: Session, session_id: str, action: str) -> ReplaySession:
    row = db.execute(select(ReplaySession).where(ReplaySession.session_id == session_id).with_for_update()).scalar_one()
    transitions = {("paused", "resume"): "running", ("running", "pause"): "paused",
                   ("running", "stop"): "stopped", ("paused", "stop"): "stopped"}
    state = transitions.get((row.status, action))
    if state is None:
        raise ValueError(f"Cannot {action} a {row.status} session")
    row.status = state
    if state == "running":
        row.next_due_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return row


def advance_one(db: Session, source: pd.DataFrame, session_id: str,
                now: datetime | None = None, force: bool = False) -> ReplaySession:
    """Lock, publish 30 authentic station events, and advance sequence atomically."""
    now = now or datetime.now(timezone.utc)
    row = db.execute(select(ReplaySession).where(ReplaySession.session_id == session_id).with_for_update()).scalar_one()
    if row.status != "running":
        raise ValueError("Session is not running")
    if not force and row.next_due_at and now < row.next_due_at:
        return row
    source_time = row.start_timestamp + row.next_sequence * STEP
    if source_time > row.end_timestamp:
        row.status = "completed"
        db.commit()
        return row
    if source_time not in source.index:
        raise ValueError("Missing source interval")
    source_row = source.loc[source_time]
    if isinstance(source_row, pd.DataFrame):
        raise ValueError("Duplicate source interval")
    for station in HISTORICAL_STATIONS:
        value = source_row[station]
        db.add(ReplayStationObservation(
            session_id=row.session_id, source_sequence=row.next_sequence,
            station_name=station, observation_timestamp=source_time,
            demand_mw=None if pd.isna(value) else float(value),
            acquisition_source="simulated_scada",
            validation_status="missing_source" if pd.isna(value) else "accepted"))
    row.next_sequence += 1
    row.last_advanced_at = now
    row.next_due_at = now + timedelta(seconds=row.wall_interval_seconds)
    if row.start_timestamp + row.next_sequence * STEP > row.end_timestamp:
        row.status = "completed"
    db.commit()
    db.refresh(row)
    return row


def run_clock(session_factory, session_id: str, source: pd.DataFrame,
              poll_seconds: float = 0.2) -> None:
    """Separate process; a paused/stopped session is durable across worker restarts."""
    import time
    while True:
        with session_factory() as db:
            row = db.get(ReplaySession, session_id)
            if row is None or row.status in {"stopped", "completed"}:
                return
            if row.status == "running":
                advance_one(db, source, session_id)
        time.sleep(poll_seconds)


def set_camera_status(db: Session, session_id: str, status: str) -> None:
    if status not in {"unavailable", "unverified_sync", "backpressure"}:
        raise ValueError("Invalid camera status")
    row = db.get(ReplaySession, session_id)
    if row is None:
        raise ValueError("Unknown replay session")
    row.camera_status = status
    row.camera_checked_at = datetime.now(timezone.utc)
    db.commit()
