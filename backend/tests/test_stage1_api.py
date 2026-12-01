"""API checks use a temporary SQLite database and a local saved JPEG only."""
from datetime import datetime, timezone
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[1] / ".env")

import pandas as pd
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.models.replay_acquisition import CaptureAttempt, ReplaySession, ReplayStationObservation
from app.models.user import User
from app.ml.preprocessing.station_replay_adapter import CITY_SOUTH, MODEL_STATION_ORDER
from app.services.replay_foundation import advance_one


def test_protected_capture_limit_and_persisted_status(tmp_path, monkeypatch):
    from app.api.routes import replay_acquisition as routes
    times = pd.date_range("2024-05-08", periods=673, freq="15min")
    frame = pd.DataFrame({"timestamp": times, **{s: [55.42] * 673 for s in MODEL_STATION_ORDER}}).set_index("timestamp", drop=False)
    monkeypatch.setattr(routes, "load_source", lambda: frame)
    monkeypatch.setattr(routes, "IMAGE_ROOT", tmp_path / "images")
    engine = create_engine(f"sqlite:///{tmp_path / 'api.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[User.__table__, ReplaySession.__table__, CaptureAttempt.__table__, ReplayStationObservation.__table__])
    factory = sessionmaker(bind=engine)
    with factory() as db:
        db.add(User(username="stage1_test_operator", password_hash="fixture", role="operator", is_active=True))
        db.commit()

    def isolated_db():
        with factory() as db:
            yield db

    app.dependency_overrides[get_db] = isolated_db
    client = TestClient(app)
    try:
        assert client.get("/api/replay/active").status_code == 401
        assert client.get("/api/replay/active", headers={"Authorization": "Bearer invalid"}).status_code == 401
        auth = {"Authorization": f"Bearer {create_access_token('stage1_test_operator', 'operator')}"}
        start = times[672].to_pydatetime()
        result = client.post("/api/replay/sessions", headers=auth, json={
            "start_timestamp": start.isoformat(), "end_timestamp": start.isoformat(), "mode": "dry_run"})
        assert result.status_code == 200, result.text
        sid = result.json()["replay_session_id"]
        assert client.post(f"/api/replay/sessions/{sid}/resume", headers=auth).status_code == 200
        with factory() as db:
            advance_one(db, frame, sid, force=True)
        latest = client.get("/api/replay/active", headers=auth).json()
        assert latest["available"] is True and latest["status"] == "completed"
        endpoint = f"/api/replay/sessions/{sid}/captures/0"
        form = {"captured_at": datetime.now(timezone.utc).isoformat(), "timing_verified": "true"}
        assert client.post(endpoint, data=form, files={"file": ("huge.jpg", b"x" * 2_000_001, "image/jpeg")}, headers=auth).status_code == 413
        assert client.post(endpoint, data=form, files={"file": ("test.jpg", b"bytes", "image/jpeg")}).status_code == 401
        response = client.post(endpoint, data=form, files={"file": ("test.jpg", b"bytes", "image/jpeg")}, headers=auth)
        assert response.status_code == 200, response.text
        state = client.get(f"/api/replay/sessions/{sid}", headers=auth).json()
        assert state["current_interval"]["accepted_stations"] == 30
        assert state["latest_capture"]["validation_status"] == "pending"
        interval = client.get(f"/api/replay/sessions/{sid}/intervals/0", headers=auth).json()
        assert interval["accepted_stations"] == 30 and interval["city_south_status"] == "pending_or_missing"
        image = client.get(state["latest_capture"]["image_reference"], headers=auth)
        assert image.status_code == 200 and image.content == b"bytes"
    finally:
        app.dependency_overrides.clear()
        client.close()
        engine.dispose()
