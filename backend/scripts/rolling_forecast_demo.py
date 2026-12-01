from pathlib import Path
import sys
import subprocess
import time


# ============================================================
# PROJECT PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# CONFIGURATION
# ============================================================

# Number of historical observations to replay during this demo.
#
# IMPORTANT:
# We already have 24 observations replayed.
#
# To demonstrate rolling forecasting, we need NEW observations.
#
# Start with 5 new observations.
# ============================================================

NEW_RECORDS = 5

# Number of seconds between replayed observations.
#
# 5 seconds means:
#
# database observation
#       ↓
# wait 5 seconds
#       ↓
# next observation
#
# This is only simulation speed.
# ============================================================

REPLAY_INTERVAL = 5


# ============================================================
# FORECAST SCRIPT
# ============================================================

FORECAST_SCRIPT = (
    BACKEND_DIR
    / "scripts"
    / "run_lstm_forecast.py"
)


# ============================================================
# REPLAY SCRIPT
# ============================================================

REPLAY_SCRIPT = (
    BACKEND_DIR
    / "scripts"
    / "replay_historical_data.py"
)


# ============================================================
# RUN FORECAST ENGINE
# ============================================================

def run_forecast_engine():

    print("\n")
    print("-" * 60)
    print("RUNNING LSTM FORECAST ENGINE")
    print("-" * 60)

    result = subprocess.run(
        [
            sys.executable,
            str(FORECAST_SCRIPT),
        ],
        cwd=str(BACKEND_DIR),
    )

    if result.returncode != 0:

        raise RuntimeError(
            "LSTM forecast engine failed."
        )


# ============================================================
# RUN REPLAY ENGINE
# ============================================================

def run_replay_engine():

    print("\n")
    print("-" * 60)
    print("STARTING HISTORICAL DATA REPLAY")
    print("-" * 60)

    result = subprocess.run(
        [
            sys.executable,
            str(REPLAY_SCRIPT),
            "--records",
            str(NEW_RECORDS),
            "--interval",
            str(REPLAY_INTERVAL),
        ],
        cwd=str(BACKEND_DIR),
    )

    if result.returncode != 0:

        raise RuntimeError(
            "Historical replay engine failed."
        )


# ============================================================
# MAIN
# ============================================================

def main():

    print("=" * 60)
    print("ROLLING LSTM FORECAST DEMONSTRATION")
    print("=" * 60)

    print(
        f"\nNew replay records : {NEW_RECORDS}"
    )

    print(
        f"Replay interval    : "
        f"{REPLAY_INTERVAL} seconds"
    )

    print(
        "\nCurrent architecture:"
    )

    print(
        "historical_replay"
    )

    print(
        "       ↓"
    )

    print(
        "historical data replay"
    )

    print(
        "       ↓"
    )

    print(
        "24-hour rolling window"
    )

    print(
        "       ↓"
    )

    print(
        "LSTM"
    )

    print(
        "       ↓"
    )

    print(
        "system_forecast"
    )

    print(
        "\nStarting demonstration..."
    )

    # --------------------------------------------------------
    # STEP 1
    #
    # Generate forecast from the currently available
    # 24-hour window.
    #
    # This should detect the existing forecast and therefore
    # NOT create a duplicate.
    # --------------------------------------------------------

    print(
        "\n[STEP 1] Checking current forecast state..."
    )

    run_forecast_engine()

    # --------------------------------------------------------
    # STEP 2
    #
    # Replay NEW observations.
    #
    # The replay engine will take the next unreplayed records
    # from historical_replay.
    # --------------------------------------------------------

    print(
        "\n[STEP 2] Replaying new historical observations..."
    )

    run_replay_engine()

    # --------------------------------------------------------
    # STEP 3
    #
    # Give the database a moment to settle before running
    # inference.
    # --------------------------------------------------------

    print(
        "\nWaiting briefly before forecasting..."
    )

    time.sleep(1)

    # --------------------------------------------------------
    # STEP 4
    #
    # The latest 24 replayed observations have now changed.
    #
    # The duplicate check should therefore find no forecast
    # for the new input_end_time.
    # --------------------------------------------------------

    print(
        "\n[STEP 3] Generating rolling forecast..."
    )

    run_forecast_engine()

    # --------------------------------------------------------
    # COMPLETE
    # --------------------------------------------------------

    print(
        "\n" + "=" * 60
    )

    print(
        "ROLLING FORECAST DEMONSTRATION COMPLETED"
    )

    print(
        "=" * 60
    )


# ============================================================
# SCRIPT ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()