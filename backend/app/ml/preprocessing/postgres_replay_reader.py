
from dataclasses import dataclass

import pandas as pd
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.ml.preprocessing.station_replay_adapter import (
    MODEL_STATION_ORDER,
)


@dataclass
class ReplayData:
    matrix: pd.DataFrame
    audit: dict


def load_fy2025_replay(
    db: Session,
    dataset_id: str = "FY2025",
) -> ReplayData:
    """
    Retrieve the complete 31-station replay dataset from PostgreSQL.

    Output:
        matrix:
            timestamp + 31 station columns.

        audit:
            Dataset integrity statistics.

    Missing demand values remain NaN.
    """

    query = text("""
        SELECT
            observation_timestamp AS timestamp,
            station_name,
            demand_mw
        FROM public.model_replay_observation
        WHERE dataset_id = :dataset_id
        ORDER BY observation_timestamp, station_name
    """)

    rows = pd.read_sql_query(
        query,
        db.connection(),
        params={"dataset_id": dataset_id},
    )

    if rows.empty:
        raise ValueError(
            f"No replay observations found for {dataset_id}."
        )

    rows["timestamp"] = pd.to_datetime(
        rows["timestamp"],
        errors="raise",
    )

    # Validate exact station identities.
    actual_stations = set(rows["station_name"].unique())
    expected_stations = set(MODEL_STATION_ORDER)

    missing_stations = expected_stations - actual_stations
    unexpected_stations = actual_stations - expected_stations

    if missing_stations or unexpected_stations:
        raise ValueError(
            "Station identity mismatch. "
            f"Missing: {sorted(missing_stations)}; "
            f"Unexpected: {sorted(unexpected_stations)}"
        )

    # Reject duplicate station observations.
    duplicates = rows.duplicated(
        subset=["timestamp", "station_name"]
    )

    if duplicates.any():
        raise ValueError(
            f"Found {int(duplicates.sum())} duplicate "
            "station/timestamp observations."
        )

    # Reconstruct the wide model matrix.
    matrix = rows.pivot(
        index="timestamp",
        columns="station_name",
        values="demand_mw",
    )

    matrix = matrix.reindex(
        columns=MODEL_STATION_ORDER
    ).sort_index()

    matrix.index.name = "timestamp"
    matrix = matrix.reset_index()

    # Validate timestamp count.
    if len(matrix) != 35040:
        raise ValueError(
            f"Expected 35,040 timestamps; "
            f"found {len(matrix)}."
        )

    # Validate 15-minute spacing.
    intervals = (
        pd.to_datetime(matrix["timestamp"])
        .diff()
        .dropna()
    )

    if not intervals.eq(pd.Timedelta(minutes=15)).all():
        raise ValueError(
            "Replay timestamps are not consistently "
            "spaced at 15-minute intervals."
        )

    # Validate model column order.
    expected_columns = [
        "timestamp",
        *MODEL_STATION_ORDER,
    ]

    if list(matrix.columns) != expected_columns:
        raise ValueError(
            "Final replay matrix does not match model station order."
        )

    missing_by_station = (
        matrix[MODEL_STATION_ORDER]
        .isna()
        .sum()
        .to_dict()
    )

    audit = {
        "dataset_id": dataset_id,
        "timestamp_count": len(matrix),
        "station_count": len(MODEL_STATION_ORDER),
        "total_records": len(rows),
        "missing_values": int(
            matrix[MODEL_STATION_ORDER].isna().sum().sum()
        ),
        "negative_readings": int(
            (matrix[MODEL_STATION_ORDER] < 0).sum().sum()
        ),
        "first_timestamp": str(matrix["timestamp"].iloc[0]),
        "last_timestamp": str(matrix["timestamp"].iloc[-1]),
        "interval_minutes": 15,
        "missing_by_station": missing_by_station,
    }

    return ReplayData(
        matrix=matrix,
        audit=audit,
    )
