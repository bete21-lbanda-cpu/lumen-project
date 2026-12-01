"""Strict read-only comparison of frozen forecasts with historical observations.

This service uses only the Python standard library so the lightweight LUMEN API
runtime does not need to import the ML stack. The frozen NPZ fingerprint is
checked before parsing.
"""
from array import array
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache
import ast
import hashlib
import math
from pathlib import Path
import struct
import sys
from typing import Any
import zipfile

EPOCH = datetime(1899, 12, 30)
STEP = timedelta(minutes=15)
QUALITY_POLICY = "quality_v3"
REPEAT_MINIMUM_STEPS = 96
REPEAT_LAGS = (96, 672)
REPEAT_ABSOLUTE_DEMAND_THRESHOLD_MW = 0.01


class ObservationSourceError(ValueError):
    """The local frozen observation source does not match its verified contract."""


@dataclass(frozen=True)
class ObservationSource:
    station_names: tuple[str, ...]
    timestamps: tuple[datetime, ...]
    demand_mw: array
    quarantined: bytearray
    timestamp_index: dict[datetime, int]

    def station_observation(self, station_name: str, timestamp: datetime) -> tuple[float | None, str]:
        try:
            station_index = self.station_names.index(station_name)
        except ValueError:
            raise ObservationSourceError("Station is not in the frozen source inventory.") from None
        row_index = self.timestamp_index.get(timestamp)
        if row_index is None:
            return None, "outside_source_coverage"
        flat_index = row_index * len(self.station_names) + station_index
        value = self.demand_mw[flat_index]
        if not math.isfinite(value):
            return None, "missing_source_observation"
        if self.quarantined[flat_index]:
            return None, "repeat_quarantined"
        return value, "available"


def repeat_quarantine(raw: array, rows: int, stations: int) -> bytearray:
    """Match quality_v3 repeat quarantine exactly; this is retrospective target QA."""
    if rows <= 0 or stations <= 0 or len(raw) != rows * stations:
        raise ObservationSourceError("Observation matrix dimensions are inconsistent.")
    result = bytearray(rows * stations)
    for lag in REPEAT_LAGS:
        if lag >= rows:
            continue
        for station in range(stations):
            run_start = -1
            run_length = 0
            for source_row in range(rows - lag):
                earlier = raw[source_row * stations + station]
                later_row = source_row + lag
                later = raw[later_row * stations + station]
                exact = (
                    math.isfinite(earlier) and math.isfinite(later)
                    and abs(earlier) > REPEAT_ABSOLUTE_DEMAND_THRESHOLD_MW
                    and abs(later) > REPEAT_ABSOLUTE_DEMAND_THRESHOLD_MW
                    and earlier == later
                )
                if not exact:
                    run_start = -1
                    run_length = 0
                    continue
                if run_length == 0:
                    run_start = source_row
                run_length += 1
                if run_length == REPEAT_MINIMUM_STEPS:
                    for match_row in range(run_start, source_row + 1):
                        result[(match_row + lag) * stations + station] = 1
                elif run_length > REPEAT_MINIMUM_STEPS:
                    result[later_row * stations + station] = 1
    return result


def _read_npy(archive: zipfile.ZipFile, member: str):
    try:
        with archive.open(member) as stream:
            if stream.read(6) != b"\x93NUMPY":
                raise ObservationSourceError("Frozen NPZ contains an invalid NPY member.")
            major, _minor = stream.read(2)
            if major == 1:
                header_size = struct.unpack("<H", stream.read(2))[0]
                header_encoding = "latin1"
            elif major in (2, 3):
                header_size = struct.unpack("<I", stream.read(4))[0]
                header_encoding = "utf8" if major == 3 else "latin1"
            else:
                raise ObservationSourceError("Frozen NPZ uses an unsupported NPY version.")
            header = ast.literal_eval(stream.read(header_size).decode(header_encoding).strip())
            if header.get("fortran_order") is not False:
                raise ObservationSourceError("Fortran-ordered observation arrays are unsupported.")
            shape = header.get("shape")
            if not isinstance(shape, tuple) or any(type(value) is not int or value < 0 for value in shape):
                raise ObservationSourceError("Frozen NPY array shape is invalid.")
            descriptor = header.get("descr")
            data = stream.read()
    except (OSError, KeyError, ValueError, TypeError, UnicodeError, struct.error) as exc:
        if isinstance(exc, ObservationSourceError):
            raise
        raise ObservationSourceError("Frozen observation source is unreadable.") from exc

    if descriptor == "<f8" and len(shape) == 2:
        if len(data) != shape[0] * shape[1] * 8:
            raise ObservationSourceError("Frozen demand array length is invalid.")
        values = array("d")
        values.frombytes(data)
        if sys.byteorder != "little":
            values.byteswap()
        return shape, values
    if descriptor == "<i8" and len(shape) == 1:
        if len(data) != shape[0] * 8:
            raise ObservationSourceError("Frozen timestamp array length is invalid.")
        values = array("q")
        values.frombytes(data)
        if sys.byteorder != "little":
            values.byteswap()
        return shape, values
    if isinstance(descriptor, str) and descriptor.startswith("<U") and len(shape) == 1:
        try:
            width = int(descriptor[2:])
        except ValueError as exc:
            raise ObservationSourceError("Frozen station-name dtype is invalid.") from exc
        size = width * 4
        if width <= 0 or len(data) != shape[0] * size:
            raise ObservationSourceError("Frozen station-name array length is invalid.")
        names = tuple(
            data[index * size:(index + 1) * size].decode("utf-32le").rstrip("\x00")
            for index in range(shape[0])
        )
        return shape, names
    raise ObservationSourceError("Frozen observation source has an unexpected array dtype or shape.")


def _read_observations(source_path: str, expected_names: tuple[str, ...], expected_sha256: str):
    path = Path(source_path)
    if not path.is_file():
        raise ObservationSourceError("Frozen observation source is missing.")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest.lower() != expected_sha256.lower():
        raise ObservationSourceError("Frozen observation source fingerprint does not match.")
    try:
        with zipfile.ZipFile(path) as archive:
            names_shape, names = _read_npy(archive, "station_names.npy")
            ticks_shape, ticks = _read_npy(archive, "timestamp_ticks.npy")
            raw_shape, raw = _read_npy(archive, "demand_mw.npy")
    except (OSError, zipfile.BadZipFile) as exc:
        raise ObservationSourceError("Frozen observation source is unreadable.") from exc
    if names_shape != (31,) or names != expected_names or len(set(names)) != 31:
        raise ObservationSourceError("Frozen observation station identity/order mismatch.")
    if ticks_shape != (raw_shape[0],) or raw_shape != (len(ticks), len(names)) or len(ticks) == 0:
        raise ObservationSourceError("Frozen observation matrix shape is inconsistent.")
    if any(ticks[index] + 1 != ticks[index + 1] for index in range(len(ticks) - 1)):
        raise ObservationSourceError("Frozen observation timestamps are not a continuous quarter-hour grid.")
    quarantine = repeat_quarantine(raw, raw_shape[0], raw_shape[1])
    timestamps = tuple(EPOCH + STEP * int(tick) for tick in ticks)
    if any(right - left != STEP for left, right in zip(timestamps, timestamps[1:])):
        raise ObservationSourceError("Frozen observation timestamps are not aligned.")
    return ObservationSource(names, timestamps, raw, quarantine,
                             {stamp: offset for offset, stamp in enumerate(timestamps)})


@lru_cache(maxsize=2)
def _cached_observations(source_path, file_size, modified_ns, expected_names, expected_sha256):
    del file_size, modified_ns
    return _read_observations(source_path, expected_names, expected_sha256)


def load_observation_source(source_path: Path, expected_names: tuple[str, ...], expected_sha256: str):
    resolved = source_path.resolve()
    stat = resolved.stat()
    return _cached_observations(str(resolved), stat.st_size, stat.st_mtime_ns,
                                expected_names, expected_sha256)


def _metric_summary(forecasts, actuals, revealed_steps, target_count):
    revealed_forecasts = forecasts[:revealed_steps]
    revealed_actuals = actuals[:revealed_steps]
    pairs = [(float(forecast), float(actual))
             for forecast, actual in zip(revealed_forecasts, revealed_actuals, strict=True)
             if forecast is not None and actual is not None]
    valid_actual_count = sum(actual is not None for actual in revealed_actuals)
    valid_forecast_count = sum(forecast is not None for forecast in revealed_forecasts)
    errors = [forecast - actual for forecast, actual in pairs]
    absolute = [abs(error) for error in errors]
    squared = [error * error for error in errors]
    nonzero = [abs(forecast - actual) / abs(actual) * 100.0
               for forecast, actual in pairs if actual != 0.0]
    mae = float(sum(absolute) / len(absolute)) if pairs else None
    rmse = float((sum(squared) / len(squared)) ** 0.5) if pairs else None
    return {
        "sample_count": len(pairs),
        "revealed_actual_count": valid_actual_count,
        "missing_or_excluded_actual_count": revealed_steps - valid_actual_count,
        "forecast_available_count": valid_forecast_count,
        "mae_mw": mae,
        "rmse_mw": rmse,
        "absolute_error_sum_mw": float(sum(absolute)) if pairs else None,
        "squared_error_sum_mw2": float(sum(squared)) if pairs else None,
        "mape_percent": float(sum(nonzero) / len(nonzero)) if nonzero else None,
        "mape_sample_count": len(nonzero),
        "zero_actual_excluded_from_mape": len(pairs) - len(nonzero),
        "revealed_steps": revealed_steps,
        "unrevealed_steps": target_count - revealed_steps,
        "pair_coverage_percent_of_revealed": (
            100.0 * len(pairs) / revealed_steps if revealed_steps else None
        ),
        "actual_coverage_percent_of_revealed": (
            100.0 * valid_actual_count / revealed_steps if revealed_steps else None
        ),
        "pair_coverage_percent_of_horizon": 100.0 * len(pairs) / target_count if target_count else None,
    }


def _parse_publisher_timestamp(value: str) -> datetime:
    if not isinstance(value, str):
        raise ObservationSourceError("Forecast target timestamp is invalid.")
    try:
        stamp = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ObservationSourceError("Forecast target timestamp is invalid.") from exc
    if stamp.tzinfo is not None or stamp.second != 0 or stamp.microsecond != 0 or stamp.minute % 15:
        raise ObservationSourceError("Forecast target must be a publisher-local quarter-hour without offset.")
    return stamp


def _finite_number_or_none(value: Any) -> float | None:
    if value is None:
        return None
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ObservationSourceError("Forecast contains a non-finite or non-numeric value.")
    return float(value)


def build_station_comparison(source, station_name, target_timestamps, predicted_mw, revealed_steps):
    if station_name not in source.station_names:
        raise ObservationSourceError("Station is not in the frozen source inventory.")
    if len(target_timestamps) != len(predicted_mw):
        raise ObservationSourceError("Forecast target and prediction lengths differ.")
    if type(revealed_steps) is not int or not 0 <= revealed_steps <= len(target_timestamps):
        raise ObservationSourceError("Reveal prefix is outside the forecast horizon.")
    points, actuals, forecasts = [], [], []
    status_counts = {"available": 0, "missing_source_observation": 0,
                     "repeat_quarantined": 0, "outside_source_coverage": 0}
    for index, (target, forecast) in enumerate(zip(target_timestamps, predicted_mw, strict=True)):
        forecast_number = _finite_number_or_none(forecast)
        forecasts.append(forecast_number)
        if index >= revealed_steps:
            actual, status = None, "not_revealed"
        else:
            actual, status = source.station_observation(station_name, _parse_publisher_timestamp(target))
            status_counts[status] += 1
        actuals.append(actual)
        absolute_error = (abs(forecast_number - actual)
                          if forecast_number is not None and actual is not None else None)
        points.append({"target_timestamp": target, "forecast_mw": forecast_number,
                       "actual_mw": actual, "actual_status": status,
                       "absolute_error_mw": absolute_error,
                       "squared_error_mw2": absolute_error ** 2 if absolute_error is not None else None})
    return {"scope": "station", "station_name": station_name, "points": points,
            "actual_quality_counts": status_counts,
            "metrics": _metric_summary(forecasts, actuals, revealed_steps, len(points))}


def build_aggregate_comparison(source, station_names, target_timestamps, predicted_mw,
                               forecast_eligible_station_count, revealed_steps):
    if station_names != source.station_names or len(station_names) != 31:
        raise ObservationSourceError("Aggregate membership/order differs from the frozen 31-station manifest.")
    if len(target_timestamps) != len(predicted_mw):
        raise ObservationSourceError("Forecast target and prediction lengths differ.")
    if type(forecast_eligible_station_count) is not int or not 0 <= forecast_eligible_station_count <= 31:
        raise ObservationSourceError("Invalid forecast station eligibility count.")
    if type(revealed_steps) is not int or not 0 <= revealed_steps <= len(target_timestamps):
        raise ObservationSourceError("Reveal prefix is outside the forecast horizon.")
    from math import fsum
    points, actuals, forecasts = [], [], []
    totals = {"complete_actual_targets": 0, "incomplete_actual_targets": 0,
              "missing_station_observations": 0, "repeat_quarantined_station_observations": 0,
              "outside_source_coverage_station_observations": 0}
    for index, (target, forecast) in enumerate(zip(target_timestamps, predicted_mw, strict=True)):
        forecast_number = _finite_number_or_none(forecast)
        forecasts.append(forecast_number)
        if index >= revealed_steps:
            actual, status = None, "not_revealed"
            available = missing = quarantined = outside = 0
        else:
            readings = [source.station_observation(name, _parse_publisher_timestamp(target))
                        for name in station_names]
            available = sum(reason == "available" for _, reason in readings)
            missing = sum(reason == "missing_source_observation" for _, reason in readings)
            quarantined = sum(reason == "repeat_quarantined" for _, reason in readings)
            outside = sum(reason == "outside_source_coverage" for _, reason in readings)
            if available == 31:
                actual, status = float(fsum(value for value, _ in readings if value is not None)), "available"
                totals["complete_actual_targets"] += 1
            else:
                actual, status = None, "incomplete_station_coverage"
                totals["incomplete_actual_targets"] += 1
                totals["missing_station_observations"] += missing
                totals["repeat_quarantined_station_observations"] += quarantined
                totals["outside_source_coverage_station_observations"] += outside
        actuals.append(actual)
        points.append({"target_timestamp": target, "forecast_mw": forecast_number,
                       "actual_mw": actual, "actual_status": status,
                       "absolute_error_mw": (abs(forecast_number - actual)
                                             if forecast_number is not None and actual is not None else None),
                       "squared_error_mw2": ((forecast_number - actual) ** 2
                                             if forecast_number is not None and actual is not None else None),
                       "actual_station_count": available, "required_actual_station_count": 31,
                       "missing_station_observation_count": missing,
                       "repeat_quarantined_station_count": quarantined,
                       "outside_source_coverage_station_count": outside})
    return {"scope": "Ausgrid selected-station aggregate", "aggregate_membership": list(station_names),
            "forecast_eligible_station_count": forecast_eligible_station_count, "required_station_count": 31,
            "points": points, "actual_quality_counts": totals,
            "metrics": _metric_summary(forecasts, actuals, revealed_steps, len(points))}
