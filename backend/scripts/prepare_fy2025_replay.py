"""
Prepare the FY2025 model replay input from the supplied NPZ archive.

Run from backend root:
    python scripts/prepare_fy2025_replay.py

Expected source:
    backend/data/source/observations.npz

Outputs:
    backend/data/processed/fy2025_replay_31_station.csv
    backend/data/processed/fy2025_replay_audit.json

Important:
- This is the Ausgrid FY2025 model holdout, not ESCOM operational data.
- City South here is a complete station series, NOT a single feeder OCR reading.
- Missing values are preserved; no interpolation or imputation is performed.
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "source" / "observations.npz"
OUTPUT_DIR = ROOT / "data" / "processed"
CSV_OUTPUT = OUTPUT_DIR / "fy2025_replay_31_station.csv"
AUDIT_OUTPUT = OUTPUT_DIR / "fy2025_replay_audit.json"

EXPECTED_STATIONS = 31
EXPECTED_INTERVAL_MINUTES = 15
# The source stores quarter-hour ticks using the Excel-compatible epoch.
TICK_EPOCH = "1899-12-30"


def main():
    if not SOURCE.exists():
        raise FileNotFoundError(
            f"Missing {SOURCE}\n"
            "Copy dashboard_integration_pack/testing_data/observations.npz "
            "to backend/data/source/observations.npz first."
        )

    with np.load(SOURCE, allow_pickle=False) as archive:
        required = {"demand_mw", "timestamp_ticks", "station_names"}
        missing_keys = required.difference(archive.files)
        if missing_keys:
            raise ValueError(f"NPZ missing required arrays: {sorted(missing_keys)}")

        demand = archive["demand_mw"].astype("float64", copy=False)
        ticks = archive["timestamp_ticks"].astype("int64", copy=False)
        stations = archive["station_names"].astype(str)

    if demand.ndim != 2:
        raise ValueError(f"demand_mw must be 2-D; got shape {demand.shape}")
    if demand.shape != (len(ticks), len(stations)):
        raise ValueError(
            f"Array dimensions disagree: demand={demand.shape}, "
            f"timestamps={len(ticks)}, stations={len(stations)}"
        )
    if len(stations) != EXPECTED_STATIONS:
        raise ValueError(f"Expected {EXPECTED_STATIONS} stations, found {len(stations)}")
    if len(set(stations.tolist())) != len(stations):
        raise ValueError("Duplicate station names found.")
    if len(np.unique(ticks)) != len(ticks):
        raise ValueError("Duplicate timestamp ticks found.")
    if not np.all(np.diff(ticks) == 1):
        raise ValueError("Timestamp ticks are not a continuous 15-minute sequence.")

    timestamps = pd.Timestamp(TICK_EPOCH) + pd.to_timedelta(
        ticks * EXPECTED_INTERVAL_MINUTES, unit="min"
    )

    frame = pd.DataFrame(demand, columns=stations)
    frame.insert(0, "timestamp", timestamps)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    frame.to_csv(CSV_OUTPUT, index=False, na_rep="")

    audit = {
        "source_file": str(SOURCE.relative_to(ROOT)),
        "output_file": str(CSV_OUTPUT.relative_to(ROOT)),
        "rows": int(len(frame)),
        "station_count": int(len(stations)),
        "first_timestamp": str(timestamps[0]),
        "last_timestamp": str(timestamps[-1]),
        "interval_minutes": EXPECTED_INTERVAL_MINUTES,
        "missing_demand_values": int(np.isnan(demand).sum()),
        "negative_readings": int(np.count_nonzero(demand < 0)),
        "station_order": stations.tolist(),
        "missing_values_imputed": False,
        "source_context": "Ausgrid FY2025 held-out model observations; not ESCOM operational data",
        "city_south_warning": (
            "City South is a station-level series in this archive. "
            "Do not treat it as a single feeder OCR measurement."
        ),
    }
    AUDIT_OUTPUT.write_text(json.dumps(audit, indent=2), encoding="utf-8")

    print(json.dumps(audit, indent=2))
    print("\nReplay source prepared successfully.")


if __name__ == "__main__":
    main()
