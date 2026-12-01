
import pandas as pd
import pytest

from app.ml.preprocessing.station_replay_adapter import (
    CITY_SOUTH,
    HISTORICAL_STATIONS,
    MODEL_STATION_ORDER,
    combine_acquisition_paths,
    split_acquisition_paths,
)


def sample_frame():
    rows = []

    timestamps = pd.date_range(
        "2025-01-01",
        periods=3,
        freq="15min"
    )

    for timestamp in timestamps:
        row = {"timestamp": timestamp}

        row.update({
            station: 1.0
            for station in MODEL_STATION_ORDER
        })

        rows.append(row)

    return pd.DataFrame(rows)


def test_split_is_30_plus_1():
    historical, simulated_ocr = split_acquisition_paths(
        sample_frame()
    )

    assert len(HISTORICAL_STATIONS) == 30

    assert len([
        column for column in historical.columns
        if column != "timestamp"
    ]) == 30

    assert list(simulated_ocr.columns) == [
        "timestamp",
        "demand_mw",
        "source"
    ]

    assert set(simulated_ocr["source"]) == {
        "esp32_ocr_simulation"
    }


def test_combine_preserves_model_station_order_and_missing_ocr():
    historical, simulated_ocr = split_acquisition_paths(
        sample_frame()
    )

    sparse_ocr = simulated_ocr.iloc[[0, 2]][
        ["timestamp", "demand_mw"]
    ]

    combined = combine_acquisition_paths(
        historical,
        sparse_ocr
    )

    assert list(combined.columns) == [
        "timestamp",
        *MODEL_STATION_ORDER
    ]

    assert combined.loc[0, CITY_SOUTH] == 1.0
    assert pd.isna(combined.loc[1, CITY_SOUTH])
    assert combined.loc[2, CITY_SOUTH] == 1.0


def test_duplicate_ocr_timestamps_are_rejected():
    historical, simulated_ocr = split_acquisition_paths(
        sample_frame()
    )

    duplicate = pd.concat(
        [
            simulated_ocr,
            simulated_ocr.iloc[[0]]
        ],
        ignore_index=True
    )

    with pytest.raises(
        ValueError,
        match="duplicate timestamps"
    ):
        combine_acquisition_paths(
            historical,
            duplicate
        )
