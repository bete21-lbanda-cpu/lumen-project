"""Bounded unit tests for Stage 3F.1 comparison (standard library only)."""
from array import array
from datetime import datetime, timedelta
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

from app.services.forecast_actual_comparison import (
    ObservationSource,
    ObservationSourceError,
    build_aggregate_comparison,
    build_station_comparison,
    load_observation_source,
    repeat_quarantine,
)


class ComparisonServiceTests(unittest.TestCase):
    def setUp(self):
        self.stations = ("A", "B", "C") + tuple(f"S{i}" for i in range(28))
        first = datetime(2024, 5, 1)
        self.times = tuple(first + timedelta(minutes=15 * i) for i in range(6))
        self.ticks = tuple(int((stamp - datetime(1899, 12, 30)) / timedelta(minutes=15))
                           for stamp in self.times)
        self.raw = array("d", [value for value in [10.0, 0.0, -2.0, 12.0, 14.0, 16.0]
                               for _ in self.stations])
        self.quarantined = bytearray(len(self.raw))
        self.source = ObservationSource(
            self.stations, self.times, self.raw, self.quarantined,
            {stamp: index for index, stamp in enumerate(self.times)},
        )

    def test_station_exact_timestamp_metrics_and_reveal_prefix(self):
        targets = [stamp.isoformat() for stamp in self.times[:4]]
        comparison = build_station_comparison(self.source, "A", targets, [11.0, 1.0, -1.0, 13.0], 3)
        self.assertEqual([p["actual_mw"] for p in comparison["points"]], [10.0, 0.0, -2.0, None])
        self.assertEqual([p["actual_status"] for p in comparison["points"]],
                         ["available", "available", "available", "not_revealed"])
        self.assertEqual([p["absolute_error_mw"] for p in comparison["points"]], [1.0, 1.0, 1.0, None])
        self.assertEqual([p["squared_error_mw2"] for p in comparison["points"]], [1.0, 1.0, 1.0, None])
        self.assertEqual(comparison["metrics"]["sample_count"], 3)
        self.assertAlmostEqual(comparison["metrics"]["mae_mw"], 1.0)
        self.assertAlmostEqual(comparison["metrics"]["rmse_mw"], 1.0)
        self.assertEqual(comparison["metrics"]["mape_sample_count"], 2)
        self.assertEqual(comparison["metrics"]["zero_actual_excluded_from_mape"], 1)
        self.assertEqual(comparison["metrics"]["unrevealed_steps"], 1)

    def test_missing_repeat_and_outside_actuals_are_null(self):
        raw = array("d", self.raw)
        raw[0] = float("nan")
        quarantined = bytearray(self.quarantined)
        quarantined[31] = 1
        source = ObservationSource(self.stations, self.times, raw, quarantined,
                                   {stamp: index for index, stamp in enumerate(self.times)})
        targets = [stamp.isoformat() for stamp in self.times[:4]]
        result = build_station_comparison(source, "A", targets, [1.0] * 4, 4)
        self.assertEqual([p["actual_status"] for p in result["points"]],
                         ["missing_source_observation", "repeat_quarantined", "available", "available"])
        self.assertEqual(result["metrics"]["sample_count"], 2)
        self.assertAlmostEqual(result["metrics"]["mae_mw"], 7.0)

    def test_aggregate_requires_exact_membership_and_complete_target(self):
        targets = [self.times[0].isoformat(), self.times[-1].isoformat()]
        result = build_aggregate_comparison(self.source, self.stations, targets, [310.0, 310.0], 31, 2)
        self.assertEqual([p["actual_mw"] for p in result["points"]], [310.0, 496.0])
        with self.assertRaises(ObservationSourceError):
            build_aggregate_comparison(self.source, self.stations[:-1] + ("wrong",), targets,
                                       [310.0, 310.0], 31, 2)

    def test_aggregate_missing_one_station_suppresses_total(self):
        raw = array("d", self.raw)
        raw[3 * 31 + 7] = float("nan")
        source = ObservationSource(self.stations, self.times, raw, bytearray(self.quarantined),
                                   {stamp: index for index, stamp in enumerate(self.times)})
        result = build_aggregate_comparison(
            source, self.stations, [self.times[0].isoformat(), self.times[3].isoformat()],
            [310.0, 310.0], 31, 2
        )
        self.assertIsNotNone(result["points"][0]["actual_mw"])
        self.assertIsNone(result["points"][1]["actual_mw"])
        self.assertEqual(result["points"][1]["actual_station_count"], 30)
        self.assertEqual(result["actual_quality_counts"]["missing_station_observations"], 1)
        self.assertEqual(result["metrics"]["sample_count"], 1)

    def test_zero_pairs_return_null_metrics_not_nan(self):
        result = build_station_comparison(self.source, "A", [datetime(2025, 5, 1).isoformat()], [None], 1)
        self.assertEqual(result["metrics"]["sample_count"], 0)
        self.assertIsNone(result["metrics"]["mae_mw"])
        self.assertIsNone(result["metrics"]["rmse_mw"])
        self.assertIsNone(result["metrics"]["mape_percent"])

    def test_repeat_quarantine_uses_frozen_minimum_run_policy(self):
        mask = repeat_quarantine(array("d", [1.0] * 192), 192, 1)
        self.assertTrue(all(mask[96:192]))
        self.assertFalse(any(mask[:96]))

    @staticmethod
    def _npy(descriptor, shape, payload):
        header = repr({"descr": descriptor, "fortran_order": False, "shape": shape}) + " "
        while (10 + len(header) + 1) % 16:
            header += " "
        header += "\n"
        encoded = header.encode("latin1")
        return b"\x93NUMPY" + bytes((1, 0)) + len(encoded).to_bytes(2, "little") + encoded + payload

    def test_source_loader_checks_fingerprint_and_station_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "source.npz"
            names_payload = b"".join(name.encode("utf-32le").ljust(4 * 8, b"\x00")
                                       for name in self.stations)
            tick_values = array("q", self.ticks)
            raw_values = array("d", self.raw)
            if sys.byteorder != "little":
                tick_values.byteswap()
                raw_values.byteswap()
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("station_names.npy", self._npy("<U8", (31,), names_payload))
                archive.writestr("timestamp_ticks.npy", self._npy("<i8", (6,), tick_values.tobytes()))
                archive.writestr("demand_mw.npy", self._npy("<f8", (6, 31), raw_values.tobytes()))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            loaded = load_observation_source(path, self.stations, digest)
            self.assertEqual(loaded.timestamps, self.times)
            with self.assertRaises(ObservationSourceError):
                load_observation_source(path, self.stations, "0" * 64)


if __name__ == "__main__":
    unittest.main()
