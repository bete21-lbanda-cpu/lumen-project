"""Isolated Stage 1 tests: temporary SQLite only, no operational PostgreSQL writes."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.ml.preprocessing.station_replay_adapter import CITY_SOUTH, HISTORICAL_STATIONS, MODEL_STATION_ORDER
from app.models.replay_acquisition import Base, CaptureAttempt, ReplaySession, ReplayStationObservation
from app.services.acquisition_foundation import record_capture, process_one, recover_stale
from app.services.replay_foundation import STEP, advance_one, create_session, history_before, set_status, set_camera_status


@pytest.fixture
def source():
    times = pd.date_range("2024-05-08", periods=674, freq="15min")
    data = {station: [float(i + 10)] * 674 for i, station in enumerate(MODEL_STATION_ORDER)}
    data[CITY_SOUTH] = [55.42] * 674
    frame = pd.DataFrame({"timestamp": times, **data})
    return frame.set_index("timestamp", drop=False)


@pytest.fixture
def store(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'stage1.db'}")
    Base.metadata.create_all(engine, tables=[ReplaySession.__table__, CaptureAttempt.__table__, ReplayStationObservation.__table__])
    yield engine, tmp_path
    engine.dispose()


def new_session(db, source):
    start = source.index[672].to_pydatetime()
    end = source.index[673].to_pydatetime()
    row = create_session(db, source, start, end)
    set_status(db, row.session_id, "resume")
    return row.session_id


def good(value=55.42):
    return SimpleNamespace(success=True, raw_text=f"{value:.2f}", demand_mw=value,
                           reader_name="fixture", reader_version="1", rejection_reason=None)


def bad():
    return SimpleNamespace(success=False, raw_text=None, demand_mw=None,
                           reader_name="fixture", reader_version="1", rejection_reason="invalid_image")


def test_clock_independent_and_ordered_30_only(store, source):
    engine, _ = store
    with Session(engine) as db:
        sid = new_session(db, source)
        row = advance_one(db, source, sid, force=True)
        assert row.next_sequence == 1 and row.status == "running"
        events = db.scalars(select(ReplayStationObservation)).all()
        assert len(events) == 30
        assert {e.station_name for e in events} == set(HISTORICAL_STATIONS)
        assert CITY_SOUTH not in {e.station_name for e in events}
        assert {e.observation_timestamp for e in events} == {source.index[672]}
        row = advance_one(db, source, sid, force=True)
        assert row.next_sequence == 2 and row.status == "completed"
        assert len(db.scalars(select(ReplayStationObservation)).all()) == 60
        assert [r.observation_timestamp for r in db.scalars(select(ReplayStationObservation).where(
            ReplayStationObservation.station_name == HISTORICAL_STATIONS[0]).order_by(ReplayStationObservation.source_sequence))] == list(source.index[672:674])


def test_pause_resume_stop_and_restart_does_not_duplicate(store, source):
    engine, _ = store
    with Session(engine) as db:
        sid = new_session(db, source)
        set_status(db, sid, "pause")
        with pytest.raises(ValueError):
            advance_one(db, source, sid, force=True)
        db.rollback()
        set_status(db, sid, "resume")
        advance_one(db, source, sid, force=True)
    with Session(engine) as db:
        assert db.get(ReplaySession, sid).next_sequence == 1
        assert len(db.scalars(select(ReplayStationObservation)).all()) == 30
        set_status(db, sid, "stop")
        with pytest.raises(ValueError):
            advance_one(db, source, sid, force=True)


def test_history_preboundary_and_source_unchanged(source):
    before = sha256(source.to_csv(index=False).encode()).hexdigest()
    start = source.index[672].to_pydatetime()
    context = history_before(source, start)
    assert len(context) == 672 and context.index.max() == start - STEP
    assert CITY_SOUTH in context and context[CITY_SOUTH].iloc[-1] == 55.42
    assert sha256(source.to_csv(index=False).encode()).hexdigest() == before


def test_late_ocr_duplicate_equal_values_and_restart(store, source):
    engine, folder = store
    image_root = folder / "images"
    with Session(engine) as db:
        sid = new_session(db, source)
        advance_one(db, source, sid, force=True)
        first_time = datetime.now(timezone.utc)
        first = record_capture(db, sid, 0, b"jpeg-one", first_time, True, image_root=image_root)
        first_id = first.id
        assert first.observation_timestamp == source.index[672]
        assert Path(first.image_reference).read_bytes() == b"jpeg-one"
        assert record_capture(db, sid, 0, b"jpeg-one", first_time, True, image_root=image_root).id == first.id
        # OCR has not run, while the independent replay has already moved on.
        advance_one(db, source, sid, force=True)
        assert db.get(ReplaySession, sid).next_sequence == 2
    with Session(engine) as db:
        assert db.get(CaptureAttempt, first_id).validation_status == "pending"
        assert process_one(db, reader=lambda _: good()).validation_status == "accepted"
        second = record_capture(db, sid, 1, b"jpeg-two", datetime.now(timezone.utc), True, image_root=image_root)
        assert process_one(db, reader=lambda _: good()).validation_status == "accepted"
        same_interval = record_capture(db, sid, 0, b"another-frame", datetime.now(timezone.utc), True, image_root=image_root)
        assert process_one(db, reader=lambda _: good()).validation_status == "duplicate"
        city = db.scalars(select(ReplayStationObservation).where(ReplayStationObservation.station_name == CITY_SOUTH)).all()
        assert len(city) == 2 and {c.source_sequence for c in city} == {0, 1}
        assert {float(c.demand_mw) for c in city} == {55.42}
        assert city[0].observation_timestamp != city[1].observation_timestamp


def test_invalid_image_and_unverified_timing_are_not_accepted(store, source):
    engine, folder = store
    with Session(engine) as db:
        sid = new_session(db, source)
        advance_one(db, source, sid, force=True)
        invalid = record_capture(db, sid, 0, b"not-a-jpeg", datetime.now(timezone.utc), True,
                                 image_root=folder / "images")
        assert process_one(db, reader=lambda _: bad()).validation_status == "rejected"
        unverified = record_capture(db, sid, 0, b"some-jpeg", datetime.now(timezone.utc), False,
                                    image_root=folder / "images")
        assert process_one(db, reader=lambda _: good()).validation_status == "timing_unverified"
        assert db.scalars(select(ReplayStationObservation).where(ReplayStationObservation.station_name == CITY_SOUTH)).all() == []


def test_camera_absent_does_not_block_scada(store, source):
    engine, _ = store
    with Session(engine) as db:
        sid = new_session(db, source)
        advance_one(db, source, sid, force=True)
        assert db.scalar(select(ReplayStationObservation).where(ReplayStationObservation.station_name == CITY_SOUTH)) is None
        assert len(db.scalars(select(ReplayStationObservation)).all()) == 30
        assert db.get(ReplaySession, sid).status == "running"
        set_camera_status(db, sid, "unavailable")
        assert db.get(ReplaySession, sid).camera_status == "unavailable"


def test_create_session_is_idempotent_for_active_configuration(store, source):
    engine, _ = store
    with Session(engine) as db:
        sid = new_session(db, source)
        start = source.index[672].to_pydatetime()
        end = source.index[673].to_pydatetime()
        assert create_session(db, source, start, end).session_id == sid
        with pytest.raises(ValueError, match="existing active"):
            create_session(db, source, start, end, wall_interval_seconds=11)


def test_stale_processing_recovered_after_restart(store, source):
    engine, folder = store
    with Session(engine) as db:
        sid = new_session(db, source)
        advance_one(db, source, sid, force=True)
        attempt = record_capture(db, sid, 0, b"jpeg", datetime.now(timezone.utc), True, image_root=folder / "images")
        attempt_id = attempt.id
        attempt.validation_status = "processing"
        attempt.ocr_started_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        attempt.processing_attempts = 1
        db.commit()
    with Session(engine) as db:
        assert recover_stale(db) == 1
        assert db.get(CaptureAttempt, attempt_id).validation_status == "pending"
        assert process_one(db, reader=lambda _: good()).validation_status == "accepted"
