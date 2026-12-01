
import pandas as pd
import pytest

from app.ml.preprocessing.postgres_station_reader import (
    load_station_data,
)
from app.ml.preprocessing.station_replay_adapter import (
    CITY_SOUTH,
    HISTORICAL_STATIONS,
    MODEL_STATION_ORDER,
)


class FakeQuery:
    def __init__(self, records):
        self.records = records

    def join(self, *args, **kwargs):
        return self

    def filter(self, *args, **kwargs):
        return self

    def all(self):
        return self.records


class FakeDB:
    def __init__(self, records):
        self.records = records

    def query(self, *args, **kwargs):
        return FakeQuery(self.records)


def make_record(
    reading_id,
    timestamp,
    created_at,
    demand_mw,
    source,
    feeder_id,
    substation_name,
):
    return type(
        "Record",
        (),
        {
            "reading_id": reading_id,
            "timestamp": timestamp,
            "created_at": created_at,
            "demand_mw": demand_mw,
            "source": source,
            "feeder_id": feeder_id,
            "substation_name": substation_name,
        }
    )()


def test_reader_builds_31_station_matrix():
    timestamp = pd.Timestamp("2025-01-01 00:00:00")
    created_at = pd.Timestamp("2025-01-01 00:01:00")

    records = []

    for index, station in enumerate(HISTORICAL_STATIONS):
        records.append(
            make_record(
                index + 1,
                timestamp,
                created_at,
                10.0,
                "Historical",
                index + 1,
                station,
            )
        )

    records.append(
        make_record(
            31,
            timestamp,
            created_at,
            12.5,
            "esp32_ocr",
            13,
            CITY_SOUTH,
        )
    )

    result = load_station_data(FakeDB(records))

    assert list(result.matrix.columns) == [
        "timestamp",
        *MODEL_STATION_ORDER,
    ]

    assert result.matrix.shape == (1, 32)
    assert result.matrix.loc[0, CITY_SOUTH] == 12.5
    assert len(result.ingestion_metadata) == 31


def test_reader_rejects_missing_historical_station():
    timestamp = pd.Timestamp("2025-01-01 00:00:00")
    created_at = pd.Timestamp("2025-01-01 00:01:00")

    records = [
        make_record(
            index + 1,
            timestamp,
            created_at,
            10.0,
            "Historical",
            index + 1,
            station,
        )
        for index, station in enumerate(HISTORICAL_STATIONS[:-1])
    ]

    with pytest.raises(
        ValueError,
        match="missing for these stations"
    ):
        load_station_data(FakeDB(records))
