from pathlib import Path

import pandas as pd
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.database.session import SessionLocal
from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


# =========================================================
# CONFIGURATION
# =========================================================

DATA_FILE = Path(
    r"C:\Users\Admin\Desktop\rachel\rachel"
    r"\Filtered_35_Substations\Cleaned_Excel_Robust"
    r"\Combined\Final_Cleaned_Data\Final"
    r"\FY2019_2022_TRAINING.xlsx"
)

BATCH_SIZE = 5000

# These are historical measurements being loaded into
# PostgreSQL for development and model testing.
DATA_SOURCE = "Historical"


# =========================================================
# LOAD EXCEL DATA
# =========================================================

def load_excel():

    if not DATA_FILE.exists():
        raise FileNotFoundError(
            f"Dataset not found:\n{DATA_FILE}"
        )

    print(f"Loading dataset:\n{DATA_FILE}")

    df = pd.read_excel(
    DATA_FILE,
    nrows=10
)

    print(f"Rows loaded: {len(df):,}")
    print(f"Columns found: {len(df.columns)}")

    return df


# =========================================================
# GET FEEDER / SUBSTATION MAPPING
# =========================================================

def get_feeder_mapping(db: Session):

    rows = (
        db.query(
            Feeder.feeder_id,
            Feeder.substation_id,
            Substation.name
        )
        .join(
            Substation,
            Feeder.substation_id == Substation.substation_id
        )
        .all()
    )

    mapping = {
        row.name: row.feeder_id
        for row in rows
    }

    print(
        f"Database substations found: {len(mapping)}"
    )

    return mapping


# =========================================================
# VALIDATE DATASET
# =========================================================

def validate_dataset(df, feeder_mapping):

    if "Time" not in df.columns:
        raise ValueError(
            "The dataset must contain a 'Time' column."
        )

    substation_columns = [
        column
        for column in df.columns
        if column in feeder_mapping
    ]

    if len(substation_columns) == 0:
        raise ValueError(
            "No dataset substation columns matched "
            "the substations in PostgreSQL."
        )

    missing_from_dataset = [
        name
        for name in feeder_mapping
        if name not in df.columns
    ]

    print(
        f"Matching substation columns: "
        f"{len(substation_columns)}"
    )

    if missing_from_dataset:

        print(
            "\nWARNING: The following database "
            "substations were not found in the Excel file:"
        )

        for name in missing_from_dataset:
            print(f"  - {name}")

    return substation_columns


# =========================================================
# INSERT DATA FOR ONE SUBSTATION
# =========================================================

def insert_substation_data(
    db: Session,
    df,
    substation_name,
    feeder_id
):

    data = df[
        ["Time", substation_name]
    ].copy()

    data.columns = [
        "timestamp",
        "demand_mw"
    ]

    # Convert timestamp to datetime.
    data["timestamp"] = pd.to_datetime(
        data["timestamp"],
        errors="coerce"
    )

    # Remove rows with invalid timestamps.
    data = data.dropna(
        subset=["timestamp"]
    )

    # IMPORTANT:
    # Do not interpolate or otherwise clean missing
    # demand values here.
    #
    # This is the RAW DATA loading stage.
    # Cleaning will happen later in the preprocessing
    # pipeline.

    data = data.dropna(
        subset=["demand_mw"]
    )

    data["feeder_id"] = feeder_id

    data["source"] = DATA_SOURCE

    data["confidence"] = 100.00

    data["validation_status"] = "Accepted"

    records = data[
        [
            "feeder_id",
            "timestamp",
            "demand_mw",
            "source",
            "confidence",
            "validation_status"
        ]
    ].to_dict("records")

    inserted = 0

    for start in range(
        0,
        len(records),
        BATCH_SIZE
    ):

        batch = records[
            start:start + BATCH_SIZE
        ]

        statement = (
            insert(DemandReading)
            .values(batch)
            .on_conflict_do_nothing(
                index_elements=[
                    "feeder_id",
                    "timestamp"
                ]
            )
        )

        result = db.execute(statement)

        inserted += result.rowcount

    return inserted


# =========================================================
# MAIN LOADING FUNCTION
# =========================================================

def load_raw_demand():

    db = SessionLocal()

    try:

        # -------------------------------------------------
        # 1. Load Excel
        # -------------------------------------------------

        df = load_excel()

        # -------------------------------------------------
        # 2. Get database mapping
        # -------------------------------------------------

        feeder_mapping = get_feeder_mapping(db)

        # -------------------------------------------------
        # 3. Validate dataset
        # -------------------------------------------------

        substation_columns = validate_dataset(
            df,
            feeder_mapping
        )

        # -------------------------------------------------
        # 4. Load each substation
        # -------------------------------------------------

        total_inserted = 0

        for index, substation_name in enumerate(
            substation_columns,
            start=1
        ):

            feeder_id = feeder_mapping[
                substation_name
            ]

            print(
                f"\n[{index}/{len(substation_columns)}] "
                f"Loading {substation_name}"
            )

            inserted = insert_substation_data(
                db=db,
                df=df,
                substation_name=substation_name,
                feeder_id=feeder_id
            )

            db.commit()

            total_inserted += inserted

            print(
                f"Inserted: {inserted:,} readings"
            )

        # -------------------------------------------------
        # 5. Summary
        # -------------------------------------------------

        print("\n" + "=" * 60)

        print(
            f"TOTAL NEW READINGS INSERTED: "
            f"{total_inserted:,}"
        )

        print("=" * 60)

    except Exception as e:

        db.rollback()

        print("\nERROR:")
        print(e)

        raise

    finally:

        db.close()


# =========================================================
# RUN SCRIPT
# =========================================================

if __name__ == "__main__":
    load_raw_demand()