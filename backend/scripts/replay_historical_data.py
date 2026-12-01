# ============================================================
# HISTORICAL DATA REPLAY ENGINE
#
# Purpose:
#   Replay 2025 historical hourly demand data from PostgreSQL
#   one record at a time to simulate real-time data arrival.
#
# Usage examples:
#
#   Replay 24 records at 5 seconds each:
#       python scripts\replay_historical_data.py --records 24 --interval 5
#
#   Replay 100 records at 2 seconds each:
#       python scripts\replay_historical_data.py --records 100 --interval 2
#
#   Replay all remaining records:
#       python scripts\replay_historical_data.py --records all --interval 5
#
# IMPORTANT:
#   This script does NOT run the forecasting model yet.
# ============================================================

import sys
import time
import argparse
from pathlib import Path
from datetime import datetime, timezone


# ============================================================
# 1. ADD BACKEND TO PYTHON PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# 2. IMPORT DATABASE CONFIGURATION
# ============================================================

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay


# ============================================================
# 3. COMMAND-LINE ARGUMENTS
# ============================================================

parser = argparse.ArgumentParser(
    description=(
        "Replay historical 2025 demand data "
        "from PostgreSQL."
    )
)

parser.add_argument(
    "--records",
    default="24",
    help=(
        "Number of records to replay. "
        "Use 'all' to replay all remaining records. "
        "Default: 24"
    )
)

parser.add_argument(
    "--interval",
    type=float,
    default=5.0,
    help=(
        "Seconds to wait between observations. "
        "Default: 5"
    )
)

args = parser.parse_args()


# ============================================================
# 4. INTERPRET RECORD COUNT
# ============================================================

if args.records.lower() == "all":

    RECORD_LIMIT = None

else:

    try:

        RECORD_LIMIT = int(args.records)

    except ValueError:

        raise ValueError(
            "--records must be an integer "
            "or 'all'."
        )


# ============================================================
# 5. VALIDATE SETTINGS
# ============================================================

if RECORD_LIMIT is not None and RECORD_LIMIT <= 0:

    raise ValueError(
        "--records must be greater than zero."
    )


if args.interval < 0:

    raise ValueError(
        "--interval cannot be negative."
    )


# ============================================================
# 6. START
# ============================================================

print("=" * 70)
print("HISTORICAL DATA REPLAY ENGINE")
print("=" * 70)

if RECORD_LIMIT is None:

    print(
        "\nReplay amount:"
        " ALL remaining records"
    )

else:

    print(
        f"\nReplay amount:"
        f" {RECORD_LIMIT} records"
    )


print(
    f"Replay interval:"
    f" {args.interval} seconds"
)


print(
    "\nIMPORTANT:"
    "\nThis is historical-data replay "
    "simulating real-time operation."
)


# ============================================================
# 7. DATABASE SESSION
# ============================================================

db = SessionLocal()


try:

    # ========================================================
    # 8. CHECK DATABASE
    # ========================================================

    total_records = (
        db.query(HistoricalReplay)
        .count()
    )

    waiting_records = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == False
        )
        .count()
    )

    replayed_records = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == True
        )
        .count()
    )


    print("\nDatabase status:")
    print("-" * 70)

    print(
        "Total records      :",
        total_records
    )

    print(
        "Already replayed   :",
        replayed_records
    )

    print(
        "Waiting for replay :",
        waiting_records
    )


    # ========================================================
    # 9. CHECK DATA
    # ========================================================

    if waiting_records == 0:

        print(
            "\nNo unreplayed records are available."
        )

        sys.exit(0)


    # ========================================================
    # 10. DETERMINE NUMBER TO PROCESS
    # ========================================================

    if RECORD_LIMIT is None:

        records_to_process = waiting_records

    else:

        records_to_process = min(
            RECORD_LIMIT,
            waiting_records
        )


    print(
        "\nRecords that will be replayed:",
        records_to_process
    )


    # ========================================================
    # 11. START REPLAY
    # ========================================================

    print("\n")
    print("=" * 70)
    print("STARTING REPLAY")
    print("=" * 70)

    print(
        "\nPress CTRL+C at any time to stop the replay.\n"
    )


    records_processed = 0


    while records_processed < records_to_process:

        # ====================================================
        # Find earliest unreplayed record
        # ====================================================

        record = (
            db.query(HistoricalReplay)
            .filter(
                HistoricalReplay.is_replayed == False
            )
            .order_by(
                HistoricalReplay.source_timestamp.asc()
            )
            .first()
        )


        # ====================================================
        # No more records
        # ====================================================

        if record is None:

            print(
                "\nNo more unreplayed records."
            )

            break


        # ====================================================
        # Current replay time
        # ====================================================

        replay_time = datetime.now(
            timezone.utc
        )


        # ====================================================
        # Mark record as replayed
        # ====================================================

        record.is_replayed = True

        record.replayed_at = replay_time


        # ====================================================
        # Save to database
        # ====================================================

        db.commit()


        # ====================================================
        # Count
        # ====================================================

        records_processed += 1


        # ====================================================
        # Display released record
        # ====================================================

        print(
            f"[{records_processed:04d}/"
            f"{records_to_process:04d}] "
            f"Released observation"
        )

        print(
            f"     Historical time : "
            f"{record.source_timestamp}"
        )

        print(
            f"     Demand          : "
            f"{record.demand_mw} MW"
        )

        print(
            f"     Replay time     : "
            f"{record.replayed_at}"
        )

        print(
            f"     Database ID     : "
            f"{record.id}"
        )

        print(
            f"     Status          : "
            f"{record.is_replayed}"
        )


        # ====================================================
        # Wait before next observation
        # ====================================================

        if records_processed < records_to_process:

            print(
                f"\n     Waiting "
                f"{args.interval} seconds..."
            )

            time.sleep(
                args.interval
            )

            print()


    # ========================================================
    # 12. FINAL DATABASE STATUS
    # ========================================================

    replayed_records = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == True
        )
        .count()
    )


    remaining_records = (
        db.query(HistoricalReplay)
        .filter(
            HistoricalReplay.is_replayed == False
        )
        .count()
    )


    # ========================================================
    # 13. COMPLETE
    # ========================================================

    print("\n")
    print("=" * 70)
    print("REPLAY COMPLETE")
    print("=" * 70)

    print(
        "\nRecords replayed this run:",
        records_processed
    )

    print(
        "Total records replayed:",
        replayed_records
    )

    print(
        "Records still waiting:",
        remaining_records
    )


    print(
        "\nReplay engine completed successfully."
    )


# ============================================================
# 14. INTERRUPT HANDLING
# ============================================================

except KeyboardInterrupt:

    db.rollback()

    print(
        "\n\nReplay stopped by user."
    )


# ============================================================
# 15. ERROR HANDLING
# ============================================================

except Exception as e:

    db.rollback()

    print("\nERROR:")

    print(str(e))

    raise


# ============================================================
# 16. CLOSE DATABASE
# ============================================================

finally:

    db.close()

    print(
        "\nDatabase connection closed."
    )