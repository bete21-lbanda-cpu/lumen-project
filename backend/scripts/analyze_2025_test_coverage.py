"""
Analyze 2025 final-test coverage.

Purpose:
    Determine why some 2025 forecast origins could not be evaluated.

This script does NOT:
    - modify the database
    - modify the LSTM
    - modify the scalers
    - retrain the model
    - modify the 2025 predictions

It only analyzes hourly data continuity.
"""

from pathlib import Path

import pandas as pd


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent

DEV_FILE = (
    PROJECT_DIR
    / "dataset"
    / "hourly_demand_2019_2024.csv"
)

TEST_FILE = (
    PROJECT_DIR
    / "dataset"
    / "hourly_demand_2025.csv"
)

PREDICTIONS_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "results"
    / "final_lstm_2025_predictions.csv"
)

OUTPUT_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "results"
    / "final_lstm_2025_coverage_analysis.csv"
)


SEQUENCE_LENGTH = 24


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 70)
    print("2025 FINAL TEST COVERAGE ANALYSIS")
    print("=" * 70)
    print()

    # --------------------------------------------------------
    # 1. Check files
    # --------------------------------------------------------

    for path in [
        DEV_FILE,
        TEST_FILE,
        PREDICTIONS_FILE,
    ]:

        if not path.exists():
            raise FileNotFoundError(
                f"Required file not found:\n{path}"
            )

    # --------------------------------------------------------
    # 2. Load data
    # --------------------------------------------------------

    dev = pd.read_csv(DEV_FILE)
    test = pd.read_csv(TEST_FILE)
    predictions = pd.read_csv(PREDICTIONS_FILE)

    dev["hour_timestamp"] = pd.to_datetime(
        dev["hour_timestamp"]
    )

    test["hour_timestamp"] = pd.to_datetime(
        test["hour_timestamp"]
    )

    predictions["forecast_time"] = pd.to_datetime(
        predictions["forecast_time"]
    )

    dev = (
        dev
        .sort_values("hour_timestamp")
        .reset_index(drop=True)
    )

    test = (
        test
        .sort_values("hour_timestamp")
        .reset_index(drop=True)
    )

    # --------------------------------------------------------
    # 3. Combine development + test
    # --------------------------------------------------------

    all_data = pd.concat(
        [
            dev[
                [
                    "hour_timestamp",
                    "hourly_demand_mw",
                ]
            ],
            test[
                [
                    "hour_timestamp",
                    "hourly_demand_mw",
                ]
            ],
        ],
        ignore_index=True,
    )

    all_data = (
        all_data
        .drop_duplicates(
            subset="hour_timestamp",
            keep="first"
        )
        .sort_values("hour_timestamp")
        .reset_index(drop=True)
    )

    all_data = all_data.set_index(
        "hour_timestamp"
    )

    # --------------------------------------------------------
    # 4. Identify every 2025 forecast origin
    # --------------------------------------------------------

    evaluated_times = set(
        predictions["forecast_time"]
    )

    coverage_results = []

    for target_timestamp in test[
        "hour_timestamp"
    ]:

        history_start = (
            target_timestamp
            - pd.Timedelta(hours=24)
        )

        history_end = (
            target_timestamp
            - pd.Timedelta(hours=1)
        )

        expected = pd.date_range(
            start=history_start,
            end=history_end,
            freq="h",
        )

        missing_timestamps = [
            timestamp
            for timestamp in expected
            if timestamp not in all_data.index
        ]

        missing_values = []

        available = all_data[
            all_data.index.isin(expected)
        ]

        if not available.empty:
            missing_values = (
                available[
                    "hourly_demand_mw"
                ]
                .loc[
                    available[
                        "hourly_demand_mw"
                    ].isna()
                ]
                .index
                .tolist()
            )

        total_missing = (
            len(missing_timestamps)
            + len(missing_values)
        )

        was_evaluated = (
            target_timestamp
            in evaluated_times
        )

        if was_evaluated:
            reason = "Evaluated"
        elif total_missing > 0:
            reason = (
                "Incomplete previous 24-hour window"
            )
        else:
            reason = (
                "Other evaluation exclusion"
            )

        coverage_results.append(
            {
                "forecast_time": target_timestamp,
                "evaluated": was_evaluated,
                "missing_timestamps": len(
                    missing_timestamps
                ),
                "missing_demand_values": len(
                    missing_values
                ),
                "total_missing_history_points": (
                    total_missing
                ),
                "reason": reason,
            }
        )

    coverage = pd.DataFrame(
        coverage_results
    )

    # --------------------------------------------------------
    # 5. Save detailed coverage
    # --------------------------------------------------------

    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    coverage.to_csv(
        OUTPUT_FILE,
        index=False
    )

    # --------------------------------------------------------
    # 6. Overall statistics
    # --------------------------------------------------------

    total = len(coverage)

    evaluated = int(
        coverage["evaluated"].sum()
    )

    skipped = total - evaluated

    skipped_due_to_history = int(
        (
            coverage["reason"]
            == "Incomplete previous 24-hour window"
        ).sum()
    )

    other_skipped = int(
        (
            coverage["reason"]
            == "Other evaluation exclusion"
        ).sum()
    )

    coverage_percent = (
        evaluated / total * 100
    )

    print("OVERALL TEST COVERAGE")
    print("-" * 70)

    print(
        f"2025 test hours             : {total:,}"
    )

    print(
        f"Forecasts evaluated         : {evaluated:,}"
    )

    print(
        f"Forecasts skipped           : {skipped:,}"
    )

    print(
        f"Evaluable coverage          : "
        f"{coverage_percent:.3f}%"
    )

    print()

    print("REASON FOR SKIPPED FORECASTS")
    print("-" * 70)

    print(
        f"Incomplete 24-hour window   : "
        f"{skipped_due_to_history:,}"
    )

    print(
        f"Other exclusions            : "
        f"{other_skipped:,}"
    )

    # --------------------------------------------------------
    # 7. Monthly analysis
    # --------------------------------------------------------

    coverage["month"] = (
        coverage["forecast_time"]
        .dt.strftime("%Y-%m")
    )

    monthly = (
        coverage
        .groupby("month")
        .agg(
            total_hours=(
                "forecast_time",
                "count"
            ),
            evaluated=(
                "evaluated",
                "sum"
            ),
        )
        .reset_index()
    )

    monthly["skipped"] = (
        monthly["total_hours"]
        - monthly["evaluated"]
    )

    monthly["coverage_percent"] = (
        monthly["evaluated"]
        / monthly["total_hours"]
        * 100
    )

    print()
    print("MONTHLY COVERAGE")
    print("-" * 70)

    print(
        monthly.to_string(
            index=False,
            formatters={
                "coverage_percent":
                    "{:.3f}%".format
            }
        )
    )

    # --------------------------------------------------------
    # 8. Identify skipped periods
    # --------------------------------------------------------

    skipped_rows = coverage[
        ~coverage["evaluated"]
    ].copy()

    if not skipped_rows.empty:

        skipped_rows["gap_group"] = (
            skipped_rows[
                "forecast_time"
            ].diff()
            != pd.Timedelta(hours=1)
        ).cumsum()

        groups = (
            skipped_rows
            .groupby("gap_group")
            .agg(
                start=(
                    "forecast_time",
                    "min"
                ),
                end=(
                    "forecast_time",
                    "max"
                ),
                skipped_hours=(
                    "forecast_time",
                    "count"
                ),
            )
            .reset_index(drop=True)
        )

        groups["duration_hours"] = (
            (
                groups["end"]
                - groups["start"]
            ).dt.total_seconds()
            / 3600
            + 1
        )

        groups = groups.sort_values(
            "skipped_hours",
            ascending=False
        )

        print()
        print("LARGEST CONTINUOUS SKIPPED PERIODS")
        print("-" * 70)

        print(
            groups.head(15).to_string(
                index=False
            )
        )

    # --------------------------------------------------------
    # 9. Summary
    # --------------------------------------------------------

    print()
    print("=" * 70)
    print("COVERAGE ANALYSIS COMPLETE")
    print("=" * 70)

    print()
    print(
        f"Detailed results saved to:"
    )

    print(
        OUTPUT_FILE
    )

    print()


if __name__ == "__main__":
    main()