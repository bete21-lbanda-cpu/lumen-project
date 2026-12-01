
"""
PostgreSQL reader for the 30 + 1 station acquisition architecture.

Historical path:
    30 stations, source='Historical'.

OCR path:
    City South only, source='esp32_ocr'.

The returned matrix follows the exact model station order.
Missing readings remain NaN. No artificial values are generated.
"""

from dataclasses import dataclass

import pandas as pd
from sqlalchemy.orm import Session

from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation

from app.ml.preprocessing.station_replay_adapter import (
    CITY_SOUTH,
    HISTORICAL_STATIONS,
    MODEL_STATION_ORDER,
    combine_acquisition_paths,
)


@dataclass
class StationData:
    matrix: pd.DataFrame
    ingestion_metadata: pd.DataFrame


def load_station_data(db: Session) -> StationData:
    """
    Read accepted station demand records from PostgreSQL.

    Returns:
        matrix:
            timestamp + 31 station columns in model order.

        ingestion_metadata:
            Original reading ID, station, feeder, source,
            observation timestamp and database ingestion timestamp.
    """

    records = (
        db.query(
            DemandReading.reading_id,
            DemandReading.timestamp,
            DemandReading.created_at,
            DemandReading.demand_mw,
            DemandReading.source,
            DemandReading.feeder_id,
            Substation.name.label("substation_name"),
        )
        .join(
            Feeder,
            DemandReading.feeder_id == Feeder.feeder_id
        )
        .join(
            Substation,
            Feeder.substation_id == Substation.substation_id
        )
        .filter(
            DemandReading.validation_status == "Accepted"
        )
        .all()
    )

    if not records:
        raise ValueError("No accepted demand readings found.")

    raw = pd.DataFrame([
        {
            "reading_id": row.reading_id,
            "timestamp": row.timestamp,
            "created_at": row.created_at,
            "demand_mw": float(row.demand_mw),
            "source": row.source,
            "feeder_id": row.feeder_id,
            "substation_name": row.substation_name,
        }
        for row in records
    ])

    raw["timestamp"] = pd.to_datetime(raw["timestamp"])
    raw["created_at"] = pd.to_datetime(raw["created_at"])

    # Keep only the two explicitly defined acquisition paths.
    historical_rows = raw[
        (raw["source"] == "Historical")
        & (raw["substation_name"].isin(HISTORICAL_STATIONS))
    ].copy()

    ocr_rows = raw[
        (raw["source"] == "esp32_ocr")
        & (raw["substation_name"] == CITY_SOUTH)
    ].copy()

    if historical_rows.empty:
        raise ValueError(
            "No accepted Historical readings found for the 30 stations."
        )

    # Ensure the database contains the expected historical stations.
    found_historical = set(historical_rows["substation_name"].unique())
    missing_historical = set(HISTORICAL_STATIONS) - found_historical

    if missing_historical:
        raise ValueError(
            "Historical readings are missing for these stations: "
            f"{sorted(missing_historical)}"
        )

    # Aggregate feeder readings into station-level demand.
    # min_count=1 ensures missing values do not become zero.
    historical_grouped = (
        historical_rows
        .groupby(["timestamp", "substation_name"])["demand_mw"]
        .sum(min_count=1)
        .unstack("substation_name")
        .reset_index()
    )

    # Keep the historical station columns in model order.
    historical_grouped = historical_grouped[
        ["timestamp", *HISTORICAL_STATIONS]
    ]

    # Build the City South OCR stream separately.
    if ocr_rows.empty:
        ocr_grouped = pd.DataFrame(
            columns=["timestamp", "demand_mw"]
        )
    else:
        ocr_grouped = (
            ocr_rows
            .groupby("timestamp")["demand_mw"]
            .sum(min_count=1)
            .reset_index()
        )

    # Combine both acquisition paths.
    matrix = combine_acquisition_paths(
        historical_grouped,
        ocr_grouped
    )

    # Preserve the original acquisition details separately.
    metadata = raw[
        raw["source"].isin(["Historical", "esp32_ocr"])
    ].copy()

    metadata = metadata.rename(
        columns={
            "created_at": "ingested_at",
            "timestamp": "observation_timestamp",
        }
    )

    metadata = metadata[
        [
            "reading_id",
            "feeder_id",
            "substation_name",
            "source",
            "observation_timestamp",
            "ingested_at",
            "demand_mw",
        ]
    ].sort_values(
        ["observation_timestamp", "substation_name"]
    ).reset_index(drop=True)

    # Final schema validation.
    expected_columns = ["timestamp", *MODEL_STATION_ORDER]

    if list(matrix.columns) != expected_columns:
        raise ValueError(
            "Final matrix does not match the model station order."
        )

    return StationData(
        matrix=matrix,
        ingestion_metadata=metadata
    )
