from pathlib import Path
import sys
import subprocess
import argparse
import time


# ============================================================
# PROJECT PATH
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# SCRIPT PATHS
# ============================================================

REPLAY_SCRIPT = (
    BACKEND_DIR
    / "scripts"
    / "replay_historical_data.py"
)

FORECAST_SCRIPT = (
    BACKEND_DIR
    / "scripts"
    / "run_lstm_forecast.py"
)


# ============================================================
# RUN REPLAY FOR ONE OBSERVATION
# ============================================================

def replay_one():

    print("\n" + "-" * 60)
    print("REPLAYING ONE NEW OBSERVATION")
    print("-" * 60)

    result = subprocess.run(
        [
            sys.executable,
            str(REPLAY_SCRIPT),
            "--records",
            "1",
            "--interval",
            "0",
        ],
        cwd=str(BACKEND_DIR),
    )

    if result.returncode != 0:
        raise RuntimeError(
            "Historical replay failed."
        )


# ============================================================
# RUN LSTM FORECAST
# ============================================================

def run_forecast():

    print("\n" + "-" * 60)
    print("RUNNING LSTM FORECAST")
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
            "LSTM forecasting failed."
        )


# ============================================================
# MAIN
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description=(
            "Continuously replay historical observations "
            "and generate rolling LSTM forecasts."
        )
    )

    parser.add_argument(
        "--cycles",
        type=int,
        default=5,
        help=(
            "Number of replay/forecast cycles "
            "(default: 5)"
        ),
    )

    parser.add_argument(
        "--interval",
        type=float,
        default=5.0,
        help=(
            "Seconds between cycles "
            "(default: 5)"
        ),
    )

    args = parser.parse_args()

    # --------------------------------------------------------
    # Validate arguments
    # --------------------------------------------------------

    if args.cycles < 1:

        raise ValueError(
            "cycles must be at least 1."
        )

    if args.interval < 0:

        raise ValueError(
            "interval cannot be negative."
        )

    # --------------------------------------------------------
    # Header
    # --------------------------------------------------------

    print("=" * 60)
    print("CONTINUOUS ROLLING LSTM FORECAST DEMO")
    print("=" * 60)

    print(
        f"\nForecast cycles : {args.cycles}"
    )

    print(
        f"Cycle interval  : {args.interval} seconds"
    )

    print(
        "\nProcess:"
    )

    print(
        "1. Replay one new historical observation"
    )

    print(
        "2. Retrieve latest 24-hour window"
    )

    print(
        "3. Run LSTM inference"
    )

    print(
        "4. Save next-hour forecast"
    )

    print(
        "5. Repeat"
    )

    print(
        "\nPress CTRL+C to stop."
    )

    # --------------------------------------------------------
    # Continuous cycle
    # --------------------------------------------------------

    successful_cycles = 0

    for cycle in range(
        1,
        args.cycles + 1,
    ):

        print(
            "\n\n"
            + "=" * 60
        )

        print(
            f"CYCLE {cycle}/{args.cycles}"
        )

        print(
            "=" * 60
        )

        try:

            # ------------------------------------------------
            # Replay exactly one new observation.
            # ------------------------------------------------

            replay_one()

            # ------------------------------------------------
            # Give the database a short moment.
            # ------------------------------------------------

            time.sleep(0.5)

            # ------------------------------------------------
            # Generate next-hour forecast.
            # ------------------------------------------------

            run_forecast()

            successful_cycles += 1

            # ------------------------------------------------
            # Wait before next cycle.
            # ------------------------------------------------

            if cycle < args.cycles:

                print(
                    f"\nWaiting "
                    f"{args.interval} seconds "
                    f"before next cycle..."
                )

                time.sleep(
                    args.interval
                )

        except KeyboardInterrupt:

            print(
                "\n\nDemo stopped by user."
            )

            break

        except Exception as exc:

            print(
                "\n\nERROR DURING CYCLE"
            )

            print(
                f"Cycle: {cycle}"
            )

            print(
                f"Error: {exc}"
            )

            print(
                "\nThe continuous demo has been stopped "
                "to prevent further database changes."
            )

            break

    # --------------------------------------------------------
    # Final status
    # --------------------------------------------------------

    print(
        "\n\n"
        + "=" * 60
    )

    print(
        "CONTINUOUS DEMO FINISHED"
    )

    print(
        "=" * 60
    )

    print(
        f"Successful cycles: "
        f"{successful_cycles}/{args.cycles}"
    )


# ============================================================
# SCRIPT ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()