"""HTTP regression tests against the real isolated worker, without production DB."""
import json
import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["LUMEN_DEMO_MODE"] = "true"

import numpy as np
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.api.routes.historical_forecast import worker
from app.core.security import create_access_token
from app.database.base import Base
from app.database.session import get_db
from app.main import app
from app.services.forecast_worker import ForecastWorker, WorkerUnavailable
from app.models.reference.substation import Substation
from app.models.user import User

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "stage3b/bundle/runs/final_refit_v1/demonstrations/endpoint_forecast"
EXAMPLE = ROOT / "stage3c1/example_20240501_0515"
URL = "/api/forecast-inference/historical"
ISSUE = "2024-04-30T23:45:00"
NAMES = json.loads((ROOT / "stage3b/heldout/specification.json").read_text())["station_names"]


def main():
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine, tables=[User.__table__, Substation.__table__])
    with Session(engine) as db:
        db.add(User(username="forecast_operator_fixture", password_hash="unused", role="operator", is_active=True))
        db.add_all([Substation(substation_id=i, name=name, status="Active", region="Test")
                    for i, name in enumerate(NAMES, 1) if i not in (30, 31)])
        db.commit()

    def fixture_db():
        with Session(engine) as db:
            yield db

    app.dependency_overrides[get_db] = fixture_db
    token = create_access_token("forecast_operator_fixture", "operator")
    headers = {"Authorization": "Bearer " + token}
    pid = None
    try:
        with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
            def read(issue=ISSUE, horizon="hour", variant="primary", station=None, auth=headers):
                params = {"issue": issue, "horizon": horizon, "variant": variant}
                if station is not None:
                    params["station_id"] = station
                return client.get(URL, params=params, headers=auth)

            assert read(auth={}).status_code == 401
            assert read(auth={"Authorization": "Bearer invalid"}).status_code == 401
            demo = client.post("/auth/demo-session").json()["access_token"]
            assert read(auth={"Authorization": "Bearer " + demo}).status_code == 401
            assert worker.process is None
            for invalid in ("2024-05-01T05:01:00", "2024-05-01T05:00:00+10:00", "2025-05-01T00:00:00"):
                assert read(issue=invalid).status_code == 422
            assert read(variant="peak_emphasis").status_code == 422
            assert read(horizon="year").status_code == 422
            assert read(station=1000).status_code == 404
            assert worker.process is None
            print("Operator, demo rejection, invalid inputs, and pre-start checks passed.", flush=True)

            compared = 0
            times = {}
            for horizon, length in (("hour", 4), ("day", 96), ("week", 672)):
                roles = ("primary",) if horizon == "hour" else ("primary", "peak_emphasis")
                with np.load(BASELINE / f"curves_h{length}.npz") as saved:
                    for role in roles:
                        response = read(horizon=horizon, variant=role)
                        assert response.status_code == 200, response.text
                        payload = response.json()
                        assert payload["status"] == "complete" and payload["valid_station_count"] == 31
                        assert [row["station_id"] for row in payload["stations"]] == list(range(1, 30)) + [None, None]
                        assert [row["station_name"] for row in payload["stations"]] == NAMES
                        assert len(payload["target_timestamps"]) == length
                        np.testing.assert_array_equal(payload["target_timestamps"],
                                                      np.char.replace(saved["forecast_timestamps"], " ", "T"))
                        actual = np.array([row["predicted_mw"] for row in payload["stations"]]).T
                        np.testing.assert_array_equal(actual, saved[role])
                        compared += actual.size
                        times[f"{horizon}/{role}"] = round(payload["inference_seconds"], 3)
                        if pid is None:
                            pid = worker.process.pid
                        assert worker.process.pid == pid
            print(f"Endpoint: {compared} exact predictions; timings {times}; same worker PID throughout.", flush=True)

            response = read(issue="2024-05-01T05:15:00", horizon="week", variant="peak_emphasis", station=6)
            assert response.status_code == 200, response.text
            single = response.json()
            assert len(single["stations"]) == 1 and single["stations"][0]["station_id"] == 6
            assert len(single["stations"][0]["predicted_mw"]) == 672
            expected = np.loadtxt(EXAMPLE / "next_week_peak_emphasis.csv", delimiter=",", skiprows=1, usecols=6, dtype=np.float32)
            np.testing.assert_array_equal(single["stations"][0]["predicted_mw"], expected)
            assert single["target_timestamps"][0] == "2024-05-01T05:30:00"
            print(f"One-station historical week: 672 exact values; {single['inference_seconds']:.3f} s.", flush=True)

            for issue, status, count in (("2024-11-20T12:00:00", "partial", 29),
                                         ("2024-07-24T17:00:00", "unavailable", 0)):
                response = read(issue=issue, horizon="hour")
                assert response.status_code == 200, response.text
                data = response.json()
                assert data["status"] == status and data["valid_station_count"] == count
                assert data["unavailable_station_count"] == 31 - count
                assert "NaN" not in response.text and "Infinity" not in response.text
                for row in data["stations"]:
                    assert len(row["predicted_mw"]) == 4
                    if not row["eligible"]:
                        assert row["predicted_mw"] == [None] * 4 and row["status"] != "available"
            assert worker.process.pid == pid
            print("Partial and zero-coverage responses use JSON null. Worker remained persistent.", flush=True)
            response = client.get(URL, params={"issue": ISSUE, "horizon": "hour", "station_name": NAMES[-1]}, headers=headers)
            assert response.status_code == 200, response.text
            station = response.json()["stations"][0]
            assert station["station_name"] == NAMES[-1] and station["station_id"] is None and not station["catalogue_mapped"]
            with worker.guard:
                busy = read()
                assert busy.status_code == 503 and "Retry-After" in busy.headers
            contender = ForecastWorker()
            try:
                contender.predict(ISSUE, "next_hour", "primary", None)
            except WorkerUnavailable as exc:
                assert "model lock" in str(exc)
            else:
                raise AssertionError("Second worker acquired the model lock")
            finally:
                contender.close()
            print("Unmapped station name resolves without invented ID; parallel request and duplicate worker rejected.", flush=True)
        assert worker.process is None
        with TestClient(app, client=("203.0.113.10", 50000)) as remote:
            assert remote.get(URL, params={"issue": ISSUE, "horizon": "hour"}, headers=headers).status_code == 403
        print("Graceful worker shutdown and remote rejection passed.")
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


if __name__ == "__main__":
    main()
