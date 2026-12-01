# ============================================================
# LOAD HISTORICAL 2025 DATA INTO HISTORICAL_REPLAY
#
# Purpose:
#   Import the 2025 hourly historical test dataset into
#   PostgreSQL so it can later be replayed as simulated
#   real-time data.
#
# IMPORTANT:
#   This script DOES NOT start the replay.
# ============================================================

import sys
from pathlib import Path

import pandas as pd


# ============================================================
# 1. ADD BACKEND TO PYTHON PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# 2. IMPORT YOUR EXISTING DATABASE CONFIGURATION
# ============================================================

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay


# ============================================================
# 3. FILE CONFIGURATION
# ============================================================

CSV_FILE = (
    BACKEND_DIR.parent
    / "dataset"
    / "hourly_demand_2025.csv"
)

SOURCE_NAME = "historical_test"


# ============================================================
# 4. START
# ============================================================

print("=" * 70)
print("HISTORICAL REPLAY DATA IMPORT")
print("=" * 70)

print("\nCSV file:")
print(CSV_FILE)


# ============================================================
# 5. CHECK CSV EXISTS
# ============================================================

if not CSV_FILE.exists():

    raise FileNotFoundError(
        f"""
CSV file not found:

{CSV_FILE}

Make sure hourly_demand_2025.csv is inside:

Load_Forecast_FYP_v2.0/
└── data/
    └── hourly_demand_2025.csv
"""
    )

print("\nCSV file found.")


# ============================================================
# 6. LOAD CSV
# ============================================================

df = pd.read_csv(CSV_FILE)

print("\nCSV loaded.")

print("Rows:", len(df))

print("\nColumns:")

for column in df.columns:
    print(" -", column)


# ============================================================
# 7. REQUIRED COLUMNS
# ============================================================

required_columns = [
    "hour_timestamp",
    "hourly_demand_mw",
    "valid_15min_readings",
    "complete_hour"
]

missing_columns = [
    column
    for column in required_columns
    if column not in df.columns
]

if missing_columns:

    raise ValueError(
        "Missing required columns: "
        + ", ".join(missing_columns)
    )

print("\nRequired columns: PASSED")


# ============================================================
# 8. CONVERT TIMESTAMP
# ============================================================

df["hour_timestamp"] = pd.to_datetime(
    df["hour_timestamp"],
    errors="coerce"
)


# ============================================================
# 9. CHECK INVALID TIMESTAMPS
# ============================================================

invalid_timestamps = (
    df["hour_timestamp"].isna().sum()
)

if invalid_timestamps > 0:

    raise ValueError(
        f"Found {invalid_timestamps} invalid timestamps."
    )

print("Timestamp validation: PASSED")


# ============================================================
# 10. CHECK 2025 ONLY
# ============================================================

years = (
    df["hour_timestamp"]
    .dt.year
    .unique()
)

print("\nYears present:", sorted(years))

if not all(year == 2025 for year in years):

    raise ValueError(
        "Dataset contains years other than 2025."
    )

print("2025-only check: PASSED")


# ============================================================
# 11. CHECK COMPLETE HOURS
# ============================================================

incomplete_hours = (
    df["complete_hour"] != True
).sum()

if incomplete_hours > 0:

    print(
        f"\nWARNING: {incomplete_hours} "
        "incomplete hours found."
    )

    print(
        "Only complete hours will be imported."
    )

    df = df[
        df["complete_hour"] == True
    ].copy()

else:

    print(
        "\nComplete-hour check: PASSED"
    )


# ============================================================
# 12. CHECK DEMAND VALUES
# ============================================================

missing_demand = (
    df["hourly_demand_mw"].isna().sum()
)

if missing_demand > 0:

    raise ValueError(
        f"Found {missing_demand} missing demand values."
    )

print("Demand-value check: PASSED")


# ============================================================
# 13. CHECK DUPLICATE TIMESTAMPS
# ============================================================

duplicate_count = (
    df["hour_timestamp"]
    .duplicated()
    .sum()
)

if duplicate_count > 0:

    raise ValueError(
        f"Found {duplicate_count} duplicate timestamps."
    )

print("Duplicate timestamp check: PASSED")


# ============================================================
# 14. SORT CHRONOLOGICALLY
# ============================================================

df = (
    df.sort_values("hour_timestamp")
      .reset_index(drop=True)
)


# ============================================================
# 15. DISPLAY DATA RANGE
# ============================================================

print("\nData range:")

print(
    "First:",
    df["hour_timestamp"].min()
)

print(
    "Last :",
    df["hour_timestamp"].max()
)

print(
    "Rows :",
    len(df)
)


# ============================================================
# 16. DATABASE SESSION
# ============================================================

db = SessionLocal()


try:

    # ========================================================
    # 17. CHECK EXISTING DATA
    # ========================================================

    existing_count = (
        db.query(HistoricalReplay)
        .count()
    )

    print(
        "\nExisting historical replay records:",
        existing_count
    )


    # ========================================================
    # 18. HANDLE EXISTING DATA
    # ========================================================

    if existing_count > 0:

        print(
            "\nThe historical_replay table already "
            "contains data."
        )

        response = input(
            "\nDelete existing historical replay "
            "data and reload it? (yes/no): "
        ).strip().lower()

        if response != "yes":

            print(
                "\nImport cancelled."
            )

            sys.exit(0)


        deleted = (
            db.query(HistoricalReplay)
            .delete(
                synchronize_session=False
            )
        )

        db.commit()

        print(
            f"\nDeleted {deleted} existing records."
        )


    # ========================================================
    # 19. PREPARE DATABASE RECORDS
    # ========================================================

    records = []

    for _, row in df.iterrows():

        record = HistoricalReplay(

            source_timestamp=(
                row[
                    "hour_timestamp"
                ].to_pydatetime()
            ),

            demand_mw=float(
                row[
                    "hourly_demand_mw"
                ]
            ),

            source=SOURCE_NAME,

            is_replayed=False,

            replayed_at=None
        )

        records.append(record)


    # ========================================================
    # 20. INSERT
    # ========================================================

    db.bulk_save_objects(records)

    db.commit()

    print(
        f"\nSuccessfully inserted "
        f"{len(records)} records."
    )


    # ========================================================
    # 21. VERIFY COUNT
    # ========================================================

    database_count = (
        db.query(HistoricalReplay)
        .count()
    )

    print(
        "\nDatabase record count:",
        database_count
    )

    if database_count != len(df):

        raise ValueError(
            "Database count does not match "
            "CSV record count."
        )

    print(
        "Record-count verification: PASSED"
    )


    # ========================================================
    # 22. VERIFY REPLAY STATUS
    # ========================================================

    replayed_count = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == True
        )
        .count()
    )

    waiting_count = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == False
        )
        .count()
    )

    print("\nReplay status:")

    print(
        "Already replayed:",
        replayed_count
    )

    print(
        "Waiting for replay:",
        waiting_count
    )


    if replayed_count != 0:

        raise ValueError(
            "Some records are already marked "
            "as replayed."
        )


    if waiting_count != len(df):

        raise ValueError(
            "Not all records are waiting for replay."
        )


    print(
        "Replay-status verification: PASSED"
    )


    # ========================================================
    # 23. FIRST FIVE RECORDS
    # ========================================================

    first_records = (
        db.query(HistoricalReplay)
        .order_by(
            HistoricalReplay.source_timestamp.asc()
        )
        .limit(5)
        .all()
    )

    print(
        "\nFirst five database records:"
    )

    print("-" * 70)

    for record in first_records:

        print(
            f"ID: {record.id} | "
            f"Timestamp: {record.source_timestamp} | "
            f"Demand: {record.demand_mw} MW | "
            f"Source: {record.source} | "
            f"Replayed: {record.is_replayed} | "
            f"Replayed at: {record.replayed_at}"
        )


    # ========================================================
    # 24. LAST FIVE RECORDS
    # ========================================================

    last_records = (
        db.query(HistoricalReplay)
        .order_by(
            HistoricalReplay.source_timestamp.desc()
        )
        .limit(5)
        .all()
    )

    print(
        "\nLast five database records:"
    )

    print("-" * 70)

    for record in reversed(last_records):

        print(
            f"ID: {record.id} | "
            f"Timestamp: {record.source_timestamp} | "
            f"Demand: {record.demand_mw} MW | "
            f"Source: {record.source} | "
            f"Replayed: {record.is_replayed} | "
            f"Replayed at: {record.replayed_at}"
        )


    # ========================================================
    # 25. COMPLETE
    # ========================================================

    print("\n")
    print("=" * 70)
    print("IMPORT COMPLETE")
    print("=" * 70)

    print(
        f"\nImported records: {len(records)}"
    )

    print(
        "Records waiting for replay:",
        waiting_count
    )

    print(
        "\nThe historical data is now stored in PostgreSQL."
    )

    print(
        "The replay has NOT started."
    )


except Exception as e:

    db.rollback()

    print("\nERROR:")
    print(str(e))

    raise


finally:

    db.close()

    print(
        "\nDatabase connection closed."
    )