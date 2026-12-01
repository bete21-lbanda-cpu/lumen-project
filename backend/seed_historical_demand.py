from pathlib import Path

import pandas as pd
from sqlalchemy.dialects.postgresql import insert

from app.database.session import SessionLocal
from app.models.reference.feeder import Feeder
from app.models.operational.demand_reading import DemandReading


EXCEL_FILE = Path(
    r"C:\Users\Admin\Desktop\rachel\rachel\Filtered_35_Substations"
    r"\Cleaned_Excel_Robust\Combined\Final_Cleaned_Data\Final"
    r"\FY2022_2024_VALIDATION.xlsx"
)

DAYS_TO_LOAD = 30


FEEDER_NAMES = [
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
    "Sefton 132_11kV",
    "Surry Hills 33_11kV",
]


def load_historical_demand():

    if not EXCEL_FILE.exists():
        print(f"ERROR: Dataset not found:\n{EXCEL_FILE}")
        return

    db = SessionLocal()

    try:
        print("Reading historical dataset...")

        df = pd.read_excel(EXCEL_FILE)

        df["Time"] = pd.to_datetime(df["Time"])
        df = df.sort_values("Time")

        start_time = df["Time"].min()
        end_time = start_time + pd.Timedelta(days=DAYS_TO_LOAD)

        df = df[
            (df["Time"] >= start_time)
            & (df["Time"] < end_time)
        ].copy()

        print(f"Start time: {start_time}")
        print(f"End time:   {df['Time'].max()}")
        print(f"Time rows:  {len(df)}")

        # Get the 31 feeders from PostgreSQL
        feeders = (
            db.query(Feeder)
            .filter(Feeder.feeder_name.in_(FEEDER_NAMES))
            .all()
        )

        feeder_map = {
            feeder.feeder_name: feeder.feeder_id
            for feeder in feeders
        }

        # Confirm that all 31 feeders exist
        missing_feeders = [
            name for name in FEEDER_NAMES
            if name not in feeder_map
        ]

        if missing_feeders:
            print("\nERROR: Missing feeders:")
            for name in missing_feeders:
                print(f" - {name}")
            return

        inserted = 0
        updated = 0
        skipped = 0

        records = []

        for _, row in df.iterrows():

            timestamp = row["Time"]

            for feeder_name in FEEDER_NAMES:

                value = row[feeder_name]

                if pd.isna(value):
                    skipped += 1
                    continue

                records.append({
                    "feeder_id": feeder_map[feeder_name],
                    "timestamp": timestamp,
                    "demand_mw": round(float(value), 2),
                    "source": "Historical",
                    "confidence": 100.00,
                    "validation_status": "Accepted"
                })

        print(f"\nPrepared records: {len(records)}")
        print(f"Missing values skipped: {skipped}")

        # Insert/update in batches
        batch_size = 5000

        for i in range(0, len(records), batch_size):

            batch = records[i:i + batch_size]

            stmt = insert(DemandReading).values(batch)

            stmt = stmt.on_conflict_do_update(
                constraint="uq_demand_reading_feeder_timestamp",
                set_={
                    "demand_mw": stmt.excluded.demand_mw,
                    "source": stmt.excluded.source,
                    "confidence": stmt.excluded.confidence,
                    "validation_status": stmt.excluded.validation_status
                }
            )

            db.execute(stmt)
            db.commit()

            print(
                f"Processed {min(i + batch_size, len(records))}"
                f"/{len(records)} records..."
            )

        total = db.query(DemandReading).count()

        print("\n--------------------------------")
        print("Historical loading completed.")
        print("--------------------------------")
        print(f"Records in database: {total}")

    except Exception as e:

        db.rollback()

        print("\nERROR loading historical demand:")
        print(e)

    finally:
        db.close()


if __name__ == "__main__":
    load_historical_demand()