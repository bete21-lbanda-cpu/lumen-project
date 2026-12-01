"""Authenticated ASGI contract tests with a stubbed worker and read-only DB.

The numerical frozen-worker output is covered by the existing Stage 3B/3E
verification. These tests isolate the new API contract and do not compete for
the shared model-worker lock or connect to PostgreSQL.
"""
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import auth, forecast_comparison, historical_forecast
from app.database.session import get_db

WORKSPACE = Path(r"C:\Users\bete2\Desktop\final year project")
ISSUE = datetime(2024, 4, 30, 23, 45)
REFERENCE = {
    ("hour", "primary"): (500.742922, 500.742922, "2024-05-01T00:00:00"),
    ("day", "primary"): (489.642709, 729.374713, "2024-05-01T17:45:00"),
    ("day", "peak_emphasis"): (489.809014, 732.113783, "2024-05-01T17:45:00"),
    ("week", "primary"): (490.737592, 753.696199, "2024-05-07T17:45:00"),
    ("week", "peak_emphasis"): (490.589962, 764.858280, "2024-05-07T17:45:00"),
}
STEPS = {"hour": 4, "day": 96, "week": 672}
HORIZONS = {"hour": "next_hour", "day": "next_day", "week": "next_week"}


class _QueryResult:
    def all(self):
        return []


class _ReadOnlyDbStub:
    def rollback(self):
        return None

    def execute(self, _statement):
        return _QueryResult()


def _worker_result(stations, horizon, variant, eligible_count=31, issue=ISSUE):
    steps = STEPS[horizon]
    targets = [(issue + timedelta(minutes=15 * lead)).isoformat() for lead in range(1, steps + 1)]
    is_reference_issue = issue == ISSUE and (horizon, variant) in REFERENCE
    first, peak, _peak_target = REFERENCE.get((horizon, variant), (20.0, 23.0, ""))
    peak_index = targets.index(_peak_target) if is_reference_issue else steps - 1
    row_values = [first / 31.0] * steps
    row_values[peak_index] = peak / 31.0
    rows = []
    for index, name in enumerate(stations):
        eligible = index < eligible_count
        rows.append({
            "station": name, "eligible": eligible, "observed_issue": eligible,
            "usable_steps": 672 if eligible else 671, "required_steps": 672,
            "predicted_mw": row_values if eligible else [None] * steps,
        })
    return {
        "issue_timestamp": issue.isoformat(), "horizon": HORIZONS[horizon], "variant": variant,
        "unit": "MW", "model": "weekly-damped ETS" if horizon == "hour" else "Extra Trees",
        "model_version": "final_refit_v1", "target_timestamps": targets,
        "source_time_convention": "Ausgrid publisher-local quarter-hour labels, offset unspecified",
        "stations": rows, "valid_station_count": eligible_count,
        "unavailable_station_count": 31 - eligible_count, "inference_seconds": 0.01,
    }


class ForecastComparisonApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.old_demo = os.environ.get("LUMEN_DEMO_MODE")
        cls.old_presentation = os.environ.get("LUMEN_PRESENTATION_MODE")
        os.environ["LUMEN_DEMO_MODE"] = "true"
        os.environ["LUMEN_PRESENTATION_MODE"] = "true"
        cls.app = FastAPI()
        cls.app.include_router(auth.router)
        cls.app.include_router(forecast_comparison.router)
        cls.app.dependency_overrides[get_db] = _ReadOnlyDbStub
        cls.client = TestClient(cls.app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))
        response = cls.client.post("/auth/forecast-presentation-session")
        if response.status_code != 200:
            raise AssertionError(f"Local presentation token could not be issued: {response.status_code}")
        cls.headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
        cls.stations = tuple(json.loads(
            (WORKSPACE / "stage3b/heldout/specification.json").read_text(encoding="utf-8")
        )["station_names"])

    @classmethod
    def tearDownClass(cls):
        cls.client.close()
        for key, value in (("LUMEN_DEMO_MODE", cls.old_demo),
                           ("LUMEN_PRESENTATION_MODE", cls.old_presentation)):
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_auth_rejects_anonymous_and_ordinary_demo_token(self):
        params = {"issue": ISSUE.isoformat(), "horizon": "hour", "scope": "aggregate"}
        self.assertIn(self.client.get("/api/forecast-comparison/historical", params=params).status_code,
                      (401, 403))
        demo = self.client.post("/auth/demo-session")
        self.assertEqual(demo.status_code, 200)
        rejected = self.client.get(
            "/api/forecast-comparison/historical", params=params,
            headers={"Authorization": f"Bearer {demo.json()['access_token']}"},
        )
        self.assertEqual(rejected.status_code, 401)

    def test_five_aggregate_variants_alignment_metrics_and_reveal_default(self):
        for (horizon, variant), (first, peak, peak_time) in REFERENCE.items():
            with self.subTest(horizon=horizon, variant=variant):
                payload = _worker_result(self.stations, horizon, variant)
                events = []
                real_source = forecast_comparison._observation_source

                def source_after_forecast(names):
                    events.append("actual_source")
                    return real_source(names)

                with patch.object(forecast_comparison, "frozen_station_names", return_value=list(self.stations)), \
                     patch.object(forecast_comparison, "predict_forecast",
                                  side_effect=lambda *_args: events.append("forecast") or payload), \
                     patch.object(forecast_comparison, "_observation_source", side_effect=source_after_forecast):
                    params = {"issue": ISSUE.isoformat(), "horizon": horizon, "variant": variant,
                              "scope": "aggregate"}
                    hidden = self.client.get("/api/forecast-comparison/historical", params=params,
                                             headers=self.headers)
                    self.assertEqual(hidden.status_code, 200, hidden.text)
                    hidden_body = hidden.json()
                    self.assertTrue(all(point["actual_mw"] is None for point in hidden_body["points"]))
                    self.assertEqual(hidden_body["metrics"]["sample_count"], 0)
                    self.assertEqual(events, ["forecast", "actual_source"])
                    revealed = self.client.get(
                        "/api/forecast-comparison/historical",
                        params={**params, "reveal_steps": STEPS[horizon]}, headers=self.headers,
                    )
                    self.assertEqual(revealed.status_code, 200, revealed.text)
                    body = revealed.json()
                points = body["points"]
                self.assertEqual(len(points), STEPS[horizon])
                self.assertEqual(points[0]["target_timestamp"],
                                 (ISSUE + timedelta(minutes=15)).isoformat())
                self.assertAlmostEqual(points[0]["forecast_mw"], first, places=5)
                maximum = max(points, key=lambda point: point["forecast_mw"])
                self.assertAlmostEqual(maximum["forecast_mw"], peak, places=5)
                self.assertEqual(maximum["target_timestamp"], peak_time)
                self.assertEqual(body["metrics"]["revealed_steps"], STEPS[horizon])
                self.assertLessEqual(body["metrics"]["sample_count"], STEPS[horizon])
                self.assertFalse(body["actual_source"]["independent_physical_validation"])

    def test_individual_horizons_preserve_worker_curve(self):
        station = "City South 132_11kV"
        for horizon in ("hour", "day", "week"):
            with self.subTest(horizon=horizon):
                payload = _worker_result(self.stations, horizon, "primary")
                row = next(item for item in payload["stations"] if item["station"] == station)
                payload["stations"] = [row]
                with patch.object(forecast_comparison, "frozen_station_names", return_value=list(self.stations)), \
                     patch.object(forecast_comparison, "predict_forecast", return_value=payload):
                    response = self.client.get(
                        "/api/forecast-comparison/historical",
                        params={"issue": ISSUE.isoformat(), "horizon": horizon,
                                "station_name": station, "reveal_steps": STEPS[horizon]},
                        headers=self.headers,
                    )
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.assertEqual(len(body["points"]), STEPS[horizon])
                self.assertEqual([point["forecast_mw"] for point in body["points"]], row["predicted_mw"])

    def test_partial_and_zero_station_forecast_coverage_suppress_totals(self):
        for eligible, expected_status in ((29, "partial"), (0, "unavailable")):
            with self.subTest(eligible=eligible):
                issue = "2024-11-20T12:00:00" if eligible else "2024-07-24T17:00:00"
                payload = _worker_result(self.stations, "hour", "primary", eligible_count=eligible,
                                         issue=datetime.fromisoformat(issue))
                with patch.object(forecast_comparison, "frozen_station_names", return_value=list(self.stations)), \
                     patch.object(forecast_comparison, "predict_forecast", return_value=payload):
                    response = self.client.get(
                        "/api/forecast-comparison/historical",
                        params={"issue": issue, "horizon": "hour", "scope": "aggregate"},
                        headers=self.headers,
                    )
                self.assertEqual(response.status_code, 200, response.text)
                body = response.json()
                self.assertEqual(body["forecast_coverage"]["eligible_station_count"], eligible)
                self.assertEqual(body["forecast_coverage"]["status"], expected_status)
                self.assertTrue(all(point["forecast_mw"] is None for point in body["points"]))
                self.assertEqual(body["metrics"]["sample_count"], 0)
                self.assertIsNone(body["metrics"]["mae_mw"])

    def test_rejects_missing_station_and_reveal_beyond_horizon(self):
        base = {"issue": ISSUE.isoformat(), "horizon": "hour"}
        missing = self.client.get("/api/forecast-comparison/historical", params=base, headers=self.headers)
        self.assertEqual(missing.status_code, 422)
        out_of_range = self.client.get(
            "/api/forecast-comparison/historical", params={**base, "station_name": "City South 132_11kV",
                                                             "reveal_steps": 5}, headers=self.headers,
        )
        self.assertEqual(out_of_range.status_code, 422)


if __name__ == "__main__":
    unittest.main()
