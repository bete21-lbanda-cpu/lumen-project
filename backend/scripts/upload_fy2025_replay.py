
from pathlib import Path

import math
import pandas as pd
from sqlalchemy import text

from app.database.session import engine
from app.ml.preprocessing.station_replay_adapter import (
    MODEL_STATION_ORDER,
)

CSV_PATH = Path("data/processed/fy2025_replay_31_station.csv")

DATASET_ID = "FY2025"
SOURCE_CONTEXT = "Ausgrid FY2025 held-out model observations"

BATCH_SIZE = 500

INSERT_SQL = text("""
    INSERT INTO model_replay_observation (
        dataset_id,
        observation_timestamp,
        station_name,
        demand_mw,
        source_context
    )
    VALUES (
        :dataset_id,
        :observation_timestamp,
        :station_name,
        :demand_mw,
        :source_context
    )
    ON CONFLICT (
        dataset_id,
        observation_timestamp,
        station_name
    )
    DO NOTHING
""")


def main():
    if not CSV_PATH.exists():
        raise FileNotFoundError(
            f"Replay CSV not found: {CSV_PATH.resolve()}"
        )

    print("Starting FY2025 PostgreSQL upload...")
    print("Source:", CSV_PATH.resolve())

    expected_columns = [
        "timestamp",
        *MODEL_STATION_ORDER,
    ]

    total_timestamps = 0
    total_attempted = 0

    with engine.begin() as connection:

        # Confirm the destination table exists.
        connection.execute(
            text("""
                SELECT 1
                FROM model_replay_observation
                LIMIT 1
            """)
        )

        for chunk in pd.read_csv(
            CSV_PATH,
            chunksize=BATCH_SIZE
        ):
            if list(chunk.columns) != expected_columns:
                raise ValueError(
                    "CSV columns do not match the exact "
                    "31-station model order."
                )

            chunk["timestamp"] = pd.to_datetime(
                chunk["timestamp"],
                errors="raise"
            )

            records = []

            for row in chunk.itertuples(
                index=False,
                name=None
            ):
                timestamp = row[0].to_pydatetime()

                for index, station in enumerate(
                    MODEL_STATION_ORDER,
                    start=1
                ):
                    value = row[index]

                    if pd.isna(value):
                        demand = None
                    else:
                        demand = float(value)

                        if not math.isfinite(demand):
                            raise ValueError(
                                f"Non-finite demand value: "
                                f"{station}, {timestamp}, {demand}"
                            )

                    records.append({
                        "dataset_id": DATASET_ID,
                        "observation_timestamp": timestamp,
                        "station_name": station,
                        "demand_mw": demand,
                        "source_context": SOURCE_CONTEXT,
                    })

            connection.execute(
                INSERT_SQL,
                records
            )

            total_timestamps += len(chunk)
            total_attempted += len(records)

            print(
                f"Processed {total_timestamps:,} timestamps | "
                f"{total_attempted:,} station records attempted"
            )

        database_count = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM model_replay_observation
                WHERE dataset_id = :dataset_id
            """),
            {"dataset_id": DATASET_ID}
        ).scalar_one()

        missing_count = connection.execute(
            text("""
                SELECT COUNT(*)
                FROM model_replay_observation
                WHERE dataset_id = :dataset_id
                  AND demand_mw IS NULL
            """),
            {"dataset_id": DATASET_ID}
        ).scalar_one()

        station_count = connection.execute(
            text("""
                SELECT COUNT(DISTINCT station_name)
                FROM model_replay_observation
                WHERE dataset_id = :dataset_id
            """),
            {"dataset_id": DATASET_ID}
        ).scalar_one()

        timestamp_count = connection.execute(
            text("""
                SELECT COUNT(DISTINCT observation_timestamp)
                FROM model_replay_observation
                WHERE dataset_id = :dataset_id
            """),
            {"dataset_id": DATASET_ID}
        ).scalar_one()

    print("\n========== UPLOAD SUMMARY ==========")
    print("Dataset:", DATASET_ID)
    print("Timestamps processed:", total_timestamps)
    print("Records attempted:", total_attempted)
    print("Records in database:", database_count)
    print("Distinct stations:", station_count)
    print("Distinct timestamps:", timestamp_count)
    print("Missing demand values:", missing_count)
    print("====================================")

    if total_timestamps != 35040:
        raise RuntimeError(
            "Unexpected timestamp count. Expected 35,040."
        )

    if database_count != 35040 * 31:
        raise RuntimeError(
            "Database record count is incomplete. "
            "Expected 1,086,240 records."
        )

    if station_count != 31:
        raise RuntimeError(
            "Expected exactly 31 model stations."
        )

    if timestamp_count != 35040:
        raise RuntimeError(
            "Expected exactly 35,040 distinct timestamps."
        )

    print("\nFY2025 replay upload verified successfully.")


if __name__ == "__main__":
    main()
