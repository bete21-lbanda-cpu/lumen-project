"""
Final LSTM 2025 Error Analysis

Uses the already-generated:
    forecasting/results/final_lstm_2025_predictions.csv

This script does NOT:
    - retrain the model
    - modify the database
    - modify the model
    - modify the prediction file

It analyzes the final 2025 test predictions.
"""

from pathlib import Path

import numpy as np
import pandas as pd


# ============================================================
# PATHS
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent

PREDICTIONS_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "results"
    / "final_lstm_2025_predictions.csv"
)

OUTPUT_DIR = (
    PROJECT_DIR
    / "forecasting"
    / "results"
)

MONTHLY_FILE = (
    OUTPUT_DIR
    / "final_lstm_2025_monthly_errors.csv"
)

HOURLY_FILE = (
    OUTPUT_DIR
    / "final_lstm_2025_hourly_errors.csv"
)

LARGEST_ERRORS_FILE = (
    OUTPUT_DIR
    / "final_lstm_2025_largest_errors.csv"
)


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 70)
    print("FINAL LSTM 2025 ERROR ANALYSIS")
    print("=" * 70)
    print()

    # --------------------------------------------------------
    # 1. Check prediction file
    # --------------------------------------------------------

    if not PREDICTIONS_FILE.exists():
        raise FileNotFoundError(
            f"Prediction file not found:\n{PREDICTIONS_FILE}"
        )

    # --------------------------------------------------------
    # 2. Load predictions
    # --------------------------------------------------------

    results = pd.read_csv(
        PREDICTIONS_FILE
    )

    results["forecast_time"] = pd.to_datetime(
        results["forecast_time"]
    )

    results = (
        results
        .sort_values("forecast_time")
        .reset_index(drop=True)
    )

    print(
        f"Forecast records loaded: {len(results):,}"
    )

    print()

    # --------------------------------------------------------
    # 3. Recalculate errors to verify stored values
    # --------------------------------------------------------

    results["actual_demand_mw"] = pd.to_numeric(
        results["actual_demand_mw"]
    )

    results["predicted_demand_mw"] = pd.to_numeric(
        results["predicted_demand_mw"]
    )

    results["error_mw"] = (
        results["actual_demand_mw"]
        - results["predicted_demand_mw"]
    )

    results["absolute_error_mw"] = (
        results["error_mw"].abs()
    )

    results["ape_percent"] = np.where(
        results["actual_demand_mw"] != 0,
        (
            results["absolute_error_mw"]
            / results["actual_demand_mw"].abs()
        ) * 100,
        np.nan
    )

    # --------------------------------------------------------
    # 4. Overall metrics
    # --------------------------------------------------------

    actual = results[
        "actual_demand_mw"
    ].to_numpy()

    predicted = results[
        "predicted_demand_mw"
    ].to_numpy()

    errors = (
        actual - predicted
    )

    absolute_errors = np.abs(
        errors
    )

    mae = np.mean(
        absolute_errors
    )

    rmse = np.sqrt(
        np.mean(errors ** 2)
    )

    non_zero = actual != 0

    mape = np.mean(
        (
            absolute_errors[non_zero]
            / np.abs(actual[non_zero])
        )
    ) * 100

    mean_error = np.mean(
        errors
    )

    median_absolute_error = np.median(
        absolute_errors
    )

    max_absolute_error = np.max(
        absolute_errors
    )

    min_absolute_error = np.min(
        absolute_errors
    )

    # --------------------------------------------------------
    # 5. Accuracy within error thresholds
    # --------------------------------------------------------

    within_5 = (
        results["ape_percent"] <= 5
    ).mean() * 100

    within_10 = (
        results["ape_percent"] <= 10
    ).mean() * 100

    within_15 = (
        results["ape_percent"] <= 15
    ).mean() * 100

    # --------------------------------------------------------
    # 6. Bias / direction of error
    #
    # error = actual - predicted
    #
    # Positive = underprediction
    # Negative = overprediction
    # --------------------------------------------------------

    underpredictions = (
        results["error_mw"] > 0
    ).sum()

    overpredictions = (
        results["error_mw"] < 0
    ).sum()

    exact = (
        results["error_mw"] == 0
    ).sum()

    # --------------------------------------------------------
    # 7. Add time features
    # --------------------------------------------------------

    results["month"] = (
        results["forecast_time"]
        .dt.strftime("%Y-%m")
    )

    results["hour"] = (
        results["forecast_time"]
        .dt.hour
    )

    results["day_of_week"] = (
        results["forecast_time"]
        .dt.dayofweek
    )

    # --------------------------------------------------------
    # 8. Monthly analysis
    # --------------------------------------------------------

    monthly = (
        results
        .groupby("month")
        .agg(
            forecasts=(
                "forecast_time",
                "count"
            ),
            mae_mw=(
                "absolute_error_mw",
                "mean"
            ),
            rmse_mw=(
                "error_mw",
                lambda x: np.sqrt(
                    np.mean(x ** 2)
                )
            ),
            mape_percent=(
                "ape_percent",
                "mean"
            ),
            mean_error_mw=(
                "error_mw",
                "mean"
            ),
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # 9. Hour-of-day analysis
    # --------------------------------------------------------

    hourly = (
        results
        .groupby("hour")
        .agg(
            forecasts=(
                "forecast_time",
                "count"
            ),
            mae_mw=(
                "absolute_error_mw",
                "mean"
            ),
            rmse_mw=(
                "error_mw",
                lambda x: np.sqrt(
                    np.mean(x ** 2)
                )
            ),
            mape_percent=(
                "ape_percent",
                "mean"
            ),
            mean_error_mw=(
                "error_mw",
                "mean"
            ),
        )
        .reset_index()
    )

    # --------------------------------------------------------
    # 10. Largest absolute errors
    # --------------------------------------------------------

    largest_errors = (
        results
        .sort_values(
            "absolute_error_mw",
            ascending=False
        )
        .head(20)
        [
            [
                "forecast_time",
                "actual_demand_mw",
                "predicted_demand_mw",
                "error_mw",
                "absolute_error_mw",
                "ape_percent",
            ]
        ]
        .copy()
    )

    # --------------------------------------------------------
    # 11. Save analysis files
    # --------------------------------------------------------

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    monthly.to_csv(
        MONTHLY_FILE,
        index=False
    )

    hourly.to_csv(
        HOURLY_FILE,
        index=False
    )

    largest_errors.to_csv(
        LARGEST_ERRORS_FILE,
        index=False
    )

    # ========================================================
    # 12. Display overall results
    # ========================================================

    print("=" * 70)
    print("OVERALL 2025 ERROR ANALYSIS")
    print("=" * 70)

    print(
        f"Forecasts analyzed        : "
        f"{len(results):,}"
    )

    print()

    print(
        f"MAE                       : "
        f"{mae:.3f} MW"
    )

    print(
        f"RMSE                      : "
        f"{rmse:.3f} MW"
    )

    print(
        f"MAPE                      : "
        f"{mape:.3f}%"
    )

    print(
        f"Mean error                : "
        f"{mean_error:.3f} MW"
    )

    print(
        f"Median absolute error     : "
        f"{median_absolute_error:.3f} MW"
    )

    print(
        f"Maximum absolute error    : "
        f"{max_absolute_error:.3f} MW"
    )

    print(
        f"Minimum absolute error    : "
        f"{min_absolute_error:.3f} MW"
    )

    print()

    print("PERCENTAGE ACCURACY")
    print("-" * 70)

    print(
        f"Within ±5% error          : "
        f"{within_5:.3f}%"
    )

    print(
        f"Within ±10% error         : "
        f"{within_10:.3f}%"
    )

    print(
        f"Within ±15% error         : "
        f"{within_15:.3f}%"
    )

    print()

    print("ERROR DIRECTION")
    print("-" * 70)

    print(
        f"Underpredictions          : "
        f"{underpredictions:,}"
    )

    print(
        f"Overpredictions           : "
        f"{overpredictions:,}"
    )

    print(
        f"Exact predictions         : "
        f"{exact:,}"
    )

    print()

    # ========================================================
    # 13. Monthly results
    # ========================================================

    print("=" * 70)
    print("MONTHLY PERFORMANCE")
    print("=" * 70)

    print()

    print(
        monthly.to_string(
            index=False,
            formatters={
                "mae_mw": "{:.3f}".format,
                "rmse_mw": "{:.3f}".format,
                "mape_percent": "{:.3f}".format,
                "mean_error_mw": "{:.3f}".format,
            }
        )
    )

    print()

    # ========================================================
    # 14. Hourly results
    # ========================================================

    print("=" * 70)
    print("HOURLY PERFORMANCE")
    print("=" * 70)

    print()

    print(
        hourly.to_string(
            index=False,
            formatters={
                "mae_mw": "{:.3f}".format,
                "rmse_mw": "{:.3f}".format,
                "mape_percent": "{:.3f}".format,
                "mean_error_mw": "{:.3f}".format,
            }
        )
    )

    print()

    # ========================================================
    # 15. Largest errors
    # ========================================================

    print("=" * 70)
    print("20 LARGEST ABSOLUTE ERRORS")
    print("=" * 70)

    print()

    print(
        largest_errors.to_string(
            index=False,
            formatters={
                "actual_demand_mw": "{:.3f}".format,
                "predicted_demand_mw": "{:.3f}".format,
                "error_mw": "{:.3f}".format,
                "absolute_error_mw": "{:.3f}".format,
                "ape_percent": "{:.3f}".format,
            }
        )
    )

    print()

    # ========================================================
    # 16. Output files
    # ========================================================

    print("=" * 70)
    print("ANALYSIS FILES SAVED")
    print("=" * 70)

    print()

    print(
        f"Monthly analysis:"
    )

    print(
        MONTHLY_FILE
    )

    print()

    print(
        f"Hourly analysis:"
    )

    print(
        HOURLY_FILE
    )

    print()

    print(
        f"Largest errors:"
    )

    print(
        LARGEST_ERRORS_FILE
    )

    print()

    print("=" * 70)
    print("2025 ERROR ANALYSIS COMPLETE")
    print("=" * 70)
    print()


if __name__ == "__main__":
    main()