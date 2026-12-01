"""
Final 2025 LSTM Test Evaluation

Purpose:
    Evaluate the final LSTM model on completely unseen 2025 data.

Method:
    - Model trained on 2019-2024
    - 2025 is used only for final testing
    - For every forecast hour, use the previous 24 actual hourly observations
    - Predict the next hour
    - Compare prediction with the actual demand
    - Calculate MAE, RMSE and MAPE
    - Save detailed predictions to CSV

Important:
    This script does NOT modify PostgreSQL, replay data, or the final model.
"""

from pathlib import Path
import sys
import json

import joblib
import numpy as np
import pandas as pd
from tensorflow.keras.models import load_model


# ============================================================
# PATH SETUP
# ============================================================

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent

# Make backend imports available if needed
sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# FILE PATHS
# ============================================================

MODEL_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "models"
    / "final_lstm_model.keras"
)

FEATURE_SCALER_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "models"
    / "final_feature_scaler.pkl"
)

TARGET_SCALER_FILE = (
    PROJECT_DIR
    / "forecasting"
    / "models"
    / "final_target_scaler.pkl"
)

DEVELOPMENT_FILE = (
    PROJECT_DIR
    / "dataset"
    / "hourly_demand_2019_2024.csv"
)

TEST_FILE = (
    PROJECT_DIR
    / "dataset"
    / "hourly_demand_2025.csv"
)

RESULTS_DIR = (
    PROJECT_DIR
    / "forecasting"
    / "results"
)

RESULTS_FILE = (
    RESULTS_DIR
    / "final_lstm_2025_predictions.csv"
)

SUMMARY_FILE = (
    RESULTS_DIR
    / "final_lstm_2025_summary.json"
)


# ============================================================
# MODEL CONFIGURATION
# ============================================================

SEQUENCE_LENGTH = 24

FEATURE_COLUMNS = [
    "hourly_demand_mw",
    "hour",
    "day_of_week",
    "month",
    "is_weekend",
]


# ============================================================
# HELPER FUNCTIONS
# ============================================================

def check_file_exists(path: Path, description: str):
    """Check that a required file exists."""
    if not path.exists():
        raise FileNotFoundError(
            f"{description} not found:\n{path}"
        )


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create the same calendar features used during LSTM training."""

    df = df.copy()

    df["hour"] = df["hour_timestamp"].dt.hour

    df["day_of_week"] = df["hour_timestamp"].dt.dayofweek

    df["month"] = df["hour_timestamp"].dt.month

    df["is_weekend"] = (
        df["day_of_week"] >= 5
    ).astype(int)

    return df


def check_hourly_continuity(
    timestamps: pd.Series,
    expected_length: int = 24,
) -> bool:
    """
    Confirm that a sequence consists of consecutive hourly observations.
    """

    if len(timestamps) != expected_length:
        return False

    differences = timestamps.diff().dropna()

    return bool(
        (differences == pd.Timedelta(hours=1)).all()
    )


def calculate_metrics(results: pd.DataFrame):
    """Calculate MAE, RMSE and MAPE."""

    actual = results["actual_demand_mw"].to_numpy(
        dtype=float
    )

    predicted = results["predicted_demand_mw"].to_numpy(
        dtype=float
    )

    errors = actual - predicted

    absolute_errors = np.abs(errors)

    # MAE
    mae = np.mean(absolute_errors)

    # RMSE
    rmse = np.sqrt(
        np.mean(errors ** 2)
    )

    # MAPE
    non_zero = actual != 0

    if np.any(non_zero):
        mape = np.mean(
            np.abs(
                errors[non_zero]
                / actual[non_zero]
            )
        ) * 100
    else:
        mape = np.nan

    return mae, rmse, mape


# ============================================================
# MAIN
# ============================================================

def main():

    print()
    print("=" * 70)
    print("FINAL 2025 LSTM TEST EVALUATION")
    print("=" * 70)
    print()

    # --------------------------------------------------------
    # 1. Check required files
    # --------------------------------------------------------

    print("Checking required files...")

    check_file_exists(
        MODEL_FILE,
        "Final LSTM model"
    )

    check_file_exists(
        FEATURE_SCALER_FILE,
        "Feature scaler"
    )

    check_file_exists(
        TARGET_SCALER_FILE,
        "Target scaler"
    )

    check_file_exists(
        DEVELOPMENT_FILE,
        "2019-2024 hourly dataset"
    )

    check_file_exists(
        TEST_FILE,
        "2025 hourly test dataset"
    )

    print("All required files found.")
    print()

    # --------------------------------------------------------
    # 2. Load model and scalers
    # --------------------------------------------------------

    print("Loading final LSTM model...")

    model = load_model(
        MODEL_FILE,
        compile=False
    )

    print("LSTM model loaded.")

    print("Loading feature scaler...")
    feature_scaler = joblib.load(
        FEATURE_SCALER_FILE
    )

    print("Loading target scaler...")
    target_scaler = joblib.load(
        TARGET_SCALER_FILE
    )

    print("Scalers loaded.")
    print()

    # --------------------------------------------------------
    # 3. Load datasets
    # --------------------------------------------------------

    print("Loading hourly demand datasets...")

    dev = pd.read_csv(
        DEVELOPMENT_FILE
    )

    test = pd.read_csv(
        TEST_FILE
    )

    dev["hour_timestamp"] = pd.to_datetime(
        dev["hour_timestamp"]
    )

    test["hour_timestamp"] = pd.to_datetime(
        test["hour_timestamp"]
    )

    dev = dev.sort_values(
        "hour_timestamp"
    ).reset_index(drop=True)

    test = test.sort_values(
        "hour_timestamp"
    ).reset_index(drop=True)

    print(
        f"2019-2024 rows: {len(dev):,}"
    )

    print(
        f"2025 rows:      {len(test):,}"
    )

    print()

    # --------------------------------------------------------
    # 4. Confirm 2025 is the final test period
    # --------------------------------------------------------

    print("2025 test period:")

    print(
        f"Start: {test['hour_timestamp'].min()}"
    )

    print(
        f"End:   {test['hour_timestamp'].max()}"
    )

    print()

    # --------------------------------------------------------
    # 5. Combine historical context + 2025
    #
    # This does NOT train on 2025.
    #
    # We only use earlier actual observations to construct
    # the 24-hour input window for a 2025 forecast.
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
        .sort_values(
            "hour_timestamp"
        )
        .reset_index(drop=True)
    )

    all_data = add_calendar_features(
        all_data
    )

    # --------------------------------------------------------
    # 6. Create timestamp lookup
    # --------------------------------------------------------

    data_by_timestamp = (
        all_data
        .set_index("hour_timestamp")
        .sort_index()
    )

    # Only forecast timestamps belonging to 2025
    test_timestamps = set(
        test["hour_timestamp"]
    )

    # --------------------------------------------------------
    # 7. Walk-forward forecasting
    # --------------------------------------------------------

    print("Starting chronological walk-forward evaluation...")
    print()
    print(
        "For each 2025 hour:"
    )
    print(
        "    Previous 24 actual hours"
    )
    print(
        "              ↓"
    )
    print(
        "          Final LSTM"
    )
    print(
        "              ↓"
    )
    print(
        "        Next-hour forecast"
    )
    print(
        "              ↓"
    )
    print(
        "      Compare with actual"
    )
    print()

    results = []

    skipped_gap = 0

    total_test_hours = len(test)

    for counter, target_timestamp in enumerate(
        test["hour_timestamp"],
        start=1
    ):

        # ----------------------------------------------------
        # Target actual
        # ----------------------------------------------------

        target_row = data_by_timestamp.loc[
            target_timestamp
        ]

        actual_demand = float(
            target_row["hourly_demand_mw"]
        )

        # ----------------------------------------------------
        # Build previous 24-hour timestamps
        # ----------------------------------------------------

        history_start = (
            target_timestamp
            - pd.Timedelta(
                hours=SEQUENCE_LENGTH
            )
        )

        history_end = (
            target_timestamp
            - pd.Timedelta(hours=1)
        )

        expected_timestamps = pd.date_range(
            start=history_start,
            end=history_end,
            freq="h",
        )

        # ----------------------------------------------------
        # Check that every required hour exists
        # ----------------------------------------------------

        if not expected_timestamps.isin(
            data_by_timestamp.index
        ).all():

            skipped_gap += 1
            continue

        history = data_by_timestamp.loc[
            expected_timestamps
        ].copy()

        # ----------------------------------------------------
        # Check exact continuity
        # ----------------------------------------------------

        if not check_hourly_continuity(
            history.index.to_series(),
            SEQUENCE_LENGTH
        ):

            skipped_gap += 1
            continue

        # ----------------------------------------------------
        # Make sure no input demand is missing
        # ----------------------------------------------------

        if history[
            "hourly_demand_mw"
        ].isna().any():

            skipped_gap += 1
            continue

        # ----------------------------------------------------
        # Build model input
        # ----------------------------------------------------

        feature_df = history[
            FEATURE_COLUMNS
        ].copy()

        # ----------------------------------------------------
        # Scale using the scaler fitted during training
        # ----------------------------------------------------

        scaled_features = (
            feature_scaler.transform(
                feature_df
            )
        )

        # ----------------------------------------------------
        # Reshape for LSTM
        #
        # Expected:
        # (batch, time_steps, features)
        #
        # (1, 24, 5)
        # ----------------------------------------------------

        X = scaled_features.reshape(
            1,
            SEQUENCE_LENGTH,
            len(FEATURE_COLUMNS)
        )

        # ----------------------------------------------------
        # Generate prediction
        # ----------------------------------------------------

        scaled_prediction = model.predict(
            X,
            verbose=0
        )

        # ----------------------------------------------------
        # Convert prediction back to MW
        # ----------------------------------------------------

        predicted_demand = float(
            target_scaler.inverse_transform(
                scaled_prediction
            )[0][0]
        )

        # ----------------------------------------------------
        # Calculate errors
        # ----------------------------------------------------

        error = (
            actual_demand
            - predicted_demand
        )

        absolute_error = abs(error)

        if actual_demand != 0:
            ape = (
                absolute_error
                / abs(actual_demand)
            ) * 100
        else:
            ape = np.nan

        # ----------------------------------------------------
        # Save result
        # ----------------------------------------------------

        results.append(
            {
                "forecast_time": target_timestamp,
                "input_start_time": expected_timestamps[0],
                "input_end_time": expected_timestamps[-1],
                "actual_demand_mw": round(
                    actual_demand,
                    6
                ),
                "predicted_demand_mw": round(
                    predicted_demand,
                    6
                ),
                "error_mw": round(
                    error,
                    6
                ),
                "absolute_error_mw": round(
                    absolute_error,
                    6
                ),
                "ape_percent": round(
                    ape,
                    6
                )
                if not np.isnan(ape)
                else None,
            }
        )

        # ----------------------------------------------------
        # Progress indicator
        # ----------------------------------------------------

        if (
            counter == 1
            or counter % 250 == 0
            or counter == total_test_hours
        ):

            print(
                f"Processed {counter:,} / "
                f"{total_test_hours:,} "
                f"test hours"
            )

    # ========================================================
    # 8. Convert results to DataFrame
    # ========================================================

    results_df = pd.DataFrame(
        results
    )

    if results_df.empty:

        raise RuntimeError(
            "No valid 2025 forecasts were generated."
        )

    # ========================================================
    # 9. Calculate final metrics
    # ========================================================

    mae, rmse, mape = calculate_metrics(
        results_df
    )

    # ========================================================
    # 10. Create results directory
    # ========================================================

    RESULTS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    # ========================================================
    # 11. Save detailed predictions
    # ========================================================

    results_df.to_csv(
        RESULTS_FILE,
        index=False
    )

    # ========================================================
    # 12. Save summary
    # ========================================================

    summary = {
        "evaluation": "Final 2025 LSTM test",
        "training_period": "2019-2024",
        "test_period": "2025",
        "sequence_length_hours": SEQUENCE_LENGTH,
        "feature_columns": FEATURE_COLUMNS,
        "test_hours_available": int(
            len(test)
        ),
        "forecasts_evaluated": int(
            len(results_df)
        ),
        "forecasts_skipped_due_to_gaps": int(
            skipped_gap
        ),
        "mae_mw": round(
            float(mae),
            6
        ),
        "rmse_mw": round(
            float(rmse),
            6
        ),
        "mape_percent": round(
            float(mape),
            6
        ),
        "model_file": str(
            MODEL_FILE
        ),
    }

    with open(
        SUMMARY_FILE,
        "w",
        encoding="utf-8"
    ) as file:

        json.dump(
            summary,
            file,
            indent=4
        )

    # ========================================================
    # 13. Display final results
    # ========================================================

    print()
    print("=" * 70)
    print("FINAL 2025 LSTM TEST RESULTS")
    print("=" * 70)

    print(
        f"Training period        : 2019-2024"
    )

    print(
        f"Final test period      : 2025"
    )

    print(
        f"Test hours available   : "
        f"{len(test):,}"
    )

    print(
        f"Forecasts evaluated    : "
        f"{len(results_df):,}"
    )

    print(
        f"Forecasts skipped      : "
        f"{skipped_gap:,}"
    )

    print()

    print(
        f"MAE                    : "
        f"{mae:.3f} MW"
    )

    print(
        f"RMSE                   : "
        f"{rmse:.3f} MW"
    )

    print(
        f"MAPE                   : "
        f"{mape:.3f}%"
    )

    print()

    # ========================================================
    # 14. First and last predictions
    # ========================================================

    first = results_df.iloc[0]
    last = results_df.iloc[-1]

    print("FIRST EVALUATED FORECAST")
    print("-" * 70)

    print(
        f"Forecast time : "
        f"{first['forecast_time']}"
    )

    print(
        f"Actual        : "
        f"{first['actual_demand_mw']:.3f} MW"
    )

    print(
        f"Predicted     : "
        f"{first['predicted_demand_mw']:.3f} MW"
    )

    print(
        f"Absolute error: "
        f"{first['absolute_error_mw']:.3f} MW"
    )

    print()

    print("LAST EVALUATED FORECAST")
    print("-" * 70)

    print(
        f"Forecast time : "
        f"{last['forecast_time']}"
    )

    print(
        f"Actual        : "
        f"{last['actual_demand_mw']:.3f} MW"
    )

    print(
        f"Predicted     : "
        f"{last['predicted_demand_mw']:.3f} MW"
    )

    print(
        f"Absolute error: "
        f"{last['absolute_error_mw']:.3f} MW"
    )

    print()

    print("FILES SAVED")
    print("-" * 70)

    print(
        f"Predictions: {RESULTS_FILE}"
    )

    print(
        f"Summary:    {SUMMARY_FILE}"
    )

    print()

    print("=" * 70)
    print("FINAL 2025 EVALUATION COMPLETE")
    print("=" * 70)
    print()


if __name__ == "__main__":
    main()