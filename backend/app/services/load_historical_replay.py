from pathlib import Path

import pandas as pd
from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay


# Project root:
# backend/
# ├── app/
# ├── data/
#
# Therefore we go three levels up from:
# app/services/load_historical_replay.py
BASE_DIR = Path(__file__).resolve().parents[2]

DATA_FILE = (
    BASE_DIR
    / "data"
    / "processed"
    / "hourly_2025_processed.csv"
)


def load_historical_replay():
    print("=" * 60)
    print("LOADING 2025 HOURLY DATA INTO HISTORICAL REPLAY")
    print("=" * 60)

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found:\n{DATA_FILE}"
        )

    df = pd.read_csv(DATA_FILE)

    print(f"Dataset: {DATA_FILE}")
    print(f"Rows found: {len(df)}")
    print(f"Columns: {list(df.columns)}")

    # Make sure timestamp is datetime
    df["hour_timestamp"] = pd.to_datetime(
        df["hour_timestamp"]
    )

    # Only use complete hours
    if "complete_hour" in df.columns:
        df = df[df["complete_hour"] == True].copy()

    # Remove rows without demand
    df = df.dropna(
        subset=["hour_timestamp", "hourly_demand_mw"]
    )

    print(f"Complete hourly rows to load: {len(df)}")

    db = SessionLocal()

    try:
        inserted = 0
        skipped = 0

        for _, row in df.iterrows():

            timestamp = row["hour_timestamp"]

            # Check whether this timestamp already exists
            existing = db.execute(
                select(HistoricalReplay).where(
                    HistoricalReplay.source_timestamp == timestamp
                )
            ).scalar_one_or_none()

            if existing:
                skipped += 1
                continue

            record = HistoricalReplay(
                source_timestamp=timestamp,
                demand_mw=float(row["hourly_demand_mw"]),
                source="2025_test",
                is_replayed=False,
            )

            db.add(record)
            inserted += 1

        db.commit()

        print()
        print("LOAD COMPLETE")
        print("-" * 60)
        print(f"Inserted: {inserted}")
        print(f"Skipped:  {skipped}")
        print(f"Total:    {inserted + skipped}")
        print("-" * 60)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    load_historical_replay()