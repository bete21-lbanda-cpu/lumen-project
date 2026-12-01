
"""
30 + 1 acquisition-path adapter for the FY2025 replay.

Historical path:
    30 stations, excluding City South.

OCR path:
    City South only. During replay, its station-level source series is used
    as a SIMULATED OCR input. It is not a real feeder measurement.

The final output is aligned to the model's canonical 31-station order.
Missing values are preserved. No interpolation, zero-filling, or timestamp
shifting is performed here.
"""

from pathlib import Path

import pandas as pd


TIMESTAMP_COLUMN = "timestamp"
CITY_SOUTH = "City South 132_11kV"

MODEL_STATION_ORDER = [
    "Auburn 33_11kV",
    "Bankstown 132_11kV",
    "Blakehurst 33_11kV",
    "Campsie 33_11kV",
    "Castle Cove 132_11kV",
    "City South 132_11kV",
    "Clovelly 132_11kV",
    "Cronulla 132_11kV",
    "Crows Nest 132_11kV",
    "Dalley St 132_11kV",
    "Dee Why West 33_11kV",
    "Gore Hill 33_11kV",
    "Hornsby 132_11kV",
    "Killarney 33_11kV",
    "Maroubra 132_11kV",
    "Mascot 33_11kV",
    "Meadowbank 132_11kV",
    "Menai 132_11kV",
    "Miranda 33_11kV",
    "Mortdale 33_11kV",
    "Mosman 132_11kV",
    "Narrabeen 33_11kV",
    "North Sydney 132_11kV",
    "Paddington 33_11kV",
    "Pennant Hills 132_11kV",
    "Potts Hill 132_11kV",
    "Pymble 33_11kV",
    "Revesby 132_11kV",
    "Rose Bay 132_11kV",
    "Strathfield South 132_11kV",
    "Waverley 132_11kV",
]

HISTORICAL_STATIONS = [
    station for station in MODEL_STATION_ORDER
    if station != CITY_SOUTH
]


def _validate_timestamps(frame: pd.DataFrame, label: str) -> pd.DataFrame:
    if TIMESTAMP_COLUMN not in frame.columns:
        raise ValueError(
            f"{label} must contain a '{TIMESTAMP_COLUMN}' column."
        )

    result = frame.copy()
    result[TIMESTAMP_COLUMN] = pd.to_datetime(
        result[TIMESTAMP_COLUMN],
        errors="raise"
    )

    if result[TIMESTAMP_COLUMN].isna().any():
        raise ValueError(f"{label} contains null timestamps.")

    if result[TIMESTAMP_COLUMN].duplicated().any():
        duplicates = (
            result.loc[
                result[TIMESTAMP_COLUMN].duplicated(keep=False),
                TIMESTAMP_COLUMN
            ]
            .head(5)
            .astype(str)
            .tolist()
        )
        raise ValueError(
            f"{label} contains duplicate timestamps: {duplicates}"
        )

    return (
        result.sort_values(TIMESTAMP_COLUMN)
        .reset_index(drop=True)
    )


def load_replay_source(csv_path: str | Path) -> pd.DataFrame:
    """Load and validate the prepared 31-station replay CSV."""

    path = Path(csv_path)

    if not path.exists():
        raise FileNotFoundError(
            f"Replay source not found: {path}"
        )

    frame = pd.read_csv(path)
    frame = _validate_timestamps(frame, "Replay source")

    expected = [
        TIMESTAMP_COLUMN,
        *MODEL_STATION_ORDER
    ]

    missing = [
        column for column in expected
        if column not in frame.columns
    ]

    unexpected = [
        column for column in frame.columns
        if column not in expected
    ]

    if missing or unexpected:
        raise ValueError(
            "Replay source columns do not match the model station schema. "
            f"Missing={missing}; unexpected={unexpected}"
        )

    frame = frame[expected]

    for station in MODEL_STATION_ORDER:
        frame[station] = pd.to_numeric(
            frame[station],
            errors="coerce"
        )

    return frame


def split_acquisition_paths(
    replay_frame: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Split the 31-station replay into:
      - historical_loader: 30 stations
      - simulated_ocr: City South only

    City South is a station-level historical sequence routed through
    the OCR simulation path. It is NOT an actual feeder measurement.
    """

    frame = _validate_timestamps(
        replay_frame,
        "Replay frame"
    )

    required = [
        TIMESTAMP_COLUMN,
        *MODEL_STATION_ORDER
    ]

    missing = [
        column for column in required
        if column not in frame.columns
    ]

    if missing:
        raise ValueError(
            f"Replay frame is missing columns: {missing}"
        )

    historical = frame[
        [TIMESTAMP_COLUMN, *HISTORICAL_STATIONS]
    ].copy()

    simulated_ocr = frame[
        [TIMESTAMP_COLUMN, CITY_SOUTH]
    ].rename(
        columns={CITY_SOUTH: "demand_mw"}
    )

    simulated_ocr["source"] = "esp32_ocr_simulation"

    return historical, simulated_ocr


def combine_acquisition_paths(
    historical_loader: pd.DataFrame,
    ocr_readings: pd.DataFrame,
) -> pd.DataFrame:
    """
    Combine 30 historical stations with one City South OCR stream.

    ocr_readings must contain:
        timestamp, demand_mw

    Missing OCR timestamps remain NaN.
    They are never filled or shifted.
    """

    historical = _validate_timestamps(
        historical_loader,
        "Historical loader"
    )

    ocr = _validate_timestamps(
        ocr_readings,
        "OCR readings"
    )

    missing_historical = [
        station for station in HISTORICAL_STATIONS
        if station not in historical.columns
    ]

    if missing_historical:
        raise ValueError(
            "Historical loader is missing 30-path stations: "
            f"{missing_historical}"
        )

    if "demand_mw" not in ocr.columns:
        raise ValueError(
            "OCR readings must contain 'demand_mw'."
        )

    ocr = ocr[
        [TIMESTAMP_COLUMN, "demand_mw"]
    ].rename(
        columns={"demand_mw": CITY_SOUTH}
    )

    ocr[CITY_SOUTH] = pd.to_numeric(
        ocr[CITY_SOUTH],
        errors="coerce"
    )

    combined = historical[
        [TIMESTAMP_COLUMN, *HISTORICAL_STATIONS]
    ].merge(
        ocr,
        on=TIMESTAMP_COLUMN,
        how="left",
        validate="one_to_one"
    )

    return combined[
        [TIMESTAMP_COLUMN, *MODEL_STATION_ORDER]
    ]


def make_replay_paths(csv_path: str | Path):
    """Return the 30-station historical path and simulated OCR path."""

    source = load_replay_source(csv_path)

    return split_acquisition_paths(source)
