"""Offline issue-time forecasts from the verified Stage 3B bundle."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time
import zipfile

import joblib
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
STAGE3B = ROOT.parent / "stage3b"
BUNDLE = STAGE3B / "bundle"
RUN = BUNDLE / "runs/final_refit_v1"
SOURCE = ROOT.parents[1] / "Load_Forecast_FYP_v2.0/backend/data/source/observations.npz"
sys.path.insert(0, str(BUNDLE))

from final_refit_core import CUTOFF, DevelopmentRefitData
from quality_pipeline import QualityForecastData, POLICY, bad_prefix, past_only_fill, repeat_quarantine
from tuning_core import ets_batch

STEP = pd.Timedelta(minutes=15)
ENDPOINT = CUTOFF - STEP
EPOCH = pd.Timestamp("1899-12-30")
HORIZONS = {"next_hour": 4, "next_day": 96, "next_week": 672}
ROLES = ("primary", "peak_emphasis")


def verify_file(path, digest):
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest.lower():
        raise ValueError(f"Fingerprint mismatch: {path.name}")


def issue_stamp(value):
    issue = pd.Timestamp(value)
    if pd.isna(issue) or issue.tzinfo is not None or issue != issue.floor("15min"):
        raise ValueError("Use a timezone-naive publisher-local quarter-hour.")
    if issue < ENDPOINT:
        raise ValueError("Issue precedes the frozen model training endpoint.")
    return issue


class PrefixData(QualityForecastData):
    """Use the original feature builder and eligibility functions on a causal prefix."""

    def __init__(self, development, extra, issue):
        self.names = development.names
        self.nstation = development.nstation
        self.feature_names = development.feature_names
        self.medians = development.medians
        original = np.concatenate((development.original_raw, extra))
        self.quarantine = np.concatenate((development.quarantine, repeat_quarantine(original)[len(development.raw):]))
        self.raw = np.where(self.quarantine, np.nan, original)
        self.dates = pd.date_range(development.dates[0], issue, freq=STEP)
        if len(self.dates) != len(original):
            raise ValueError("Source prefix has a missing or duplicated quarter-hour.")
        self.filled = past_only_fill(self.raw, self.quarantine, limit=POLICY["max_forward_fill_steps"])
        self.input_bad_prefix = bad_prefix(self.filled)
        target_bad = bad_prefix(self.raw)
        end = np.arange(1, len(original) + 1)
        start = np.maximum(0, end - 672)
        self.week_missing = (target_bad[end] - target_bad[start]) / (end - start)[:, None]
        self.last_bad = np.maximum.accumulate(np.where(~np.isfinite(self.filled), (end - 1)[:, None], -1), axis=0)
        cumulative = np.vstack((np.zeros((1, self.nstation)), np.cumsum(np.nan_to_num(self.filled), axis=0)))
        self.means = []
        for window in (4, 96, 672):
            start = np.maximum(0, end - window)
            average = (cumulative[end] - cumulative[start]) / (end - start)[:, None]
            average[self.input_bad_prefix[end] != self.input_bad_prefix[start]] = np.nan
            self.means.append(average)
        dates = pd.date_range(self.dates[0], issue + 672 * STEP, freq=STEP)
        hour = (dates.hour.to_numpy() + dates.minute.to_numpy() / 60) / 24
        week = dates.dayofweek.to_numpy() / 7
        year = (dates.dayofyear.to_numpy() - 1) / 365.2425
        self.calendar = np.column_stack([
            np.sin(2*np.pi*hour), np.cos(2*np.pi*hour), np.sin(2*np.pi*week), np.cos(2*np.pi*week),
            np.sin(2*np.pi*year), np.cos(2*np.pi*year), dates.dayofweek.to_numpy() >= 5,
        ]).astype(np.float32)


class HistoricalForecaster:
    def __init__(self, source=SOURCE):
        spec = json.loads((STAGE3B / "heldout/specification.json").read_text())
        bundle_manifest = json.loads((BUNDLE / "model_bundle_manifest.json").read_text())
        for item in bundle_manifest["files"]:
            verify_file(BUNDLE / item["path"], item["sha256"])
        for item in spec["fixed_model_files"]:
            verify_file(RUN / item["path"], item["sha256"])
        verify_file(source, spec["fingerprint"]["observations_sha256"])
        self.source = source
        with np.load(source, allow_pickle=False) as archive:
            self.ticks = archive["timestamp_ticks"]
            self.names = archive["station_names"].tolist()
        self.development = DevelopmentRefitData()
        with np.load(RUN / "data_preparation.npz", allow_pickle=False) as prep:
            if not (
                self.names == self.development.names == spec["station_names"] == prep["station_names"].tolist()
                and len(self.names) == len(set(self.names)) == 31
                and self.development.feature_names == prep["feature_names"].tolist()
                and np.array_equal(self.development.medians, prep["station_medians"])
            ):
                raise ValueError("Station, feature or scale contract mismatch.")
        self.ets = json.loads((RUN / "models/ETS_next_hour.json").read_text())
        if (self.ets["station_names"] != self.names or len(self.ets["parameters"]) != len(self.names)
                or self.ets["config"] != {"period": 672, "damped": True}
                or self.ets["horizon_steps"] != 4 or self.ets["train_end_exclusive"] != str(CUTOFF.date())):
            raise ValueError("ETS contract mismatch.")
        self.trees = {}
        for horizon in ("next_day", "next_week"):
            for role in ROLES:
                path = RUN / "models" / f"ExtraTrees_{horizon}_{role}.joblib"
                artifact = joblib.load(path)
                if not (
                    artifact["station_names"] == self.names and artifact["feature_names"] == self.development.feature_names
                    and artifact["estimator"].n_features_in_ == 51
                    and np.array_equal(artifact["station_scales"], self.development.medians)
                    and artifact["horizon_steps"] == HORIZONS[horizon]
                    and artifact["role"] == role and artifact["trained_before_exclusive"] == str(CUTOFF.date())
                ):
                    raise ValueError(f"Tree model contract mismatch: {path.name}")
                self.trees[horizon, role] = artifact["estimator"]

    def history(self, issue):
        if issue == ENDPOINT:
            return self.development
        tick = int((issue - EPOCH) // STEP)
        first = int(self.ticks[0])
        n = tick - first + 1
        if n <= 0 or n > len(self.ticks) or first != self.development.ticks[-1] + 1:
            raise ValueError("Issue is outside the verified observation coverage.")
        if not np.array_equal(self.ticks[:n], np.arange(first, tick + 1)):
            raise ValueError("Source prefix is off-grid or discontinuous.")
        with zipfile.ZipFile(self.source) as archive, archive.open("demand_mw.npy") as values:
            if np.lib.format.read_magic(values) != (1, 0):
                raise ValueError("Unexpected observation array format.")
            shape, fortran_order, dtype = np.lib.format.read_array_header_1_0(values)
            if shape != (len(self.ticks), len(self.names)) or fortran_order or dtype != np.dtype("<f8"):
                raise ValueError("Unexpected observation array layout.")
            byte_count = n * len(self.names) * dtype.itemsize
            payload = values.read(byte_count)
            if len(payload) != byte_count:
                raise ValueError("Observation prefix is truncated.")
            prefix = np.frombuffer(payload, dtype=dtype).reshape(n, len(self.names))
        return PrefixData(self.development, prefix, issue)

    def forecast(self, timestamp):
        started = time.perf_counter()
        issue = issue_stamp(timestamp)
        data = self.history(issue)
        origin = len(data.raw) - 1
        eligible = data.history_eligible(np.arange(data.nstation), np.full(data.nstation, origin))
        good = np.flatnonzero(eligible)
        missing = (~np.isfinite(data.filled[-672:])).sum(axis=0)
        coverage = [
            {"station": name, "eligible": bool(eligible[i]), "usable_steps": 672 - int(missing[i]),
             "observed_issue": bool(np.isfinite(data.raw[origin, i]))}
            for i, name in enumerate(self.names)
        ]
        preparation = time.perf_counter() - started
        horizons = {}
        for name, steps in HORIZONS.items():
            begin = time.perf_counter()
            dates = pd.date_range(issue + STEP, periods=steps, freq=STEP)
            curves = {}
            if steps == 4:
                curve = np.full((steps, data.nstation), np.nan, dtype=np.float32)
                if good.size:
                    histories = [data.clean_history(int(s), origin)[0] for s in good]
                    curve[:, good] = ets_batch(histories, self.ets["config"], [self.ets["parameters"][s] for s in good], steps).T
                curves["primary"] = curve
            else:
                stations = np.repeat(good, steps)
                leads = np.tile(np.arange(1, steps + 1), good.size)
                if stations.size:
                    features = data.contexts(stations, np.full(stations.size, origin), leads)
                for role in ROLES:
                    curve = np.full((steps, data.nstation), np.nan, dtype=np.float32)
                    if stations.size:
                        curve[leads - 1, stations] = self.trees[name, role].predict(features) * data.medians[stations]
                    curves[role] = curve
            for curve in curves.values():
                if not np.array_equal(np.isfinite(curve), np.broadcast_to(eligible, curve.shape)):
                    raise ValueError(f"Unexpected model output coverage: {name}")
            horizons[name] = {"timestamps": dates, "curves_mw": curves, "seconds": time.perf_counter() - begin}
        return {"issue": issue, "stations": self.names, "coverage": coverage, "horizons": horizons,
                "preparation_seconds": preparation, "total_seconds": time.perf_counter() - started}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("issue", help="Publisher-local time, YYYY-MM-DD HH:MM:SS")
    parser.add_argument("--output", type=Path, required=True, help="New directory for CSV curves and metadata")
    args = parser.parse_args()
    result = HistoricalForecaster().forecast(args.issue)
    args.output.mkdir(parents=True, exist_ok=False)
    manifest = {key: value for key, value in result.items() if key not in ("issue", "horizons")}
    manifest.update(issue=str(result["issue"]), time_convention="publisher-local labels", demand_unit="MW",
                    evaluation="offline reproduction or exploratory inference; no new independent scoring", horizons={})
    for horizon, entry in result["horizons"].items():
        manifest["horizons"][horizon] = {"steps": len(entry["timestamps"]), "seconds": entry["seconds"]}
        for role, curve in entry["curves_mw"].items():
            pd.DataFrame(curve, index=entry["timestamps"], columns=result["stations"]).to_csv(
                args.output / f"{horizon}_{role}.csv", index_label="forecast_timestamp")
    (args.output / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
