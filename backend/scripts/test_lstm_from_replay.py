"""
Test the final LSTM model using replayed historical data from PostgreSQL.

Pipeline:
PostgreSQL replay table
        ↓
Latest 24 consecutive hourly observations
        ↓
Feature construction
        ↓
Feature scaling
        ↓
LSTM inference
        ↓
Inverse target scaling
        ↓
Next-hour demand forecast

IMPORTANT:
- This script does NOT modify replay records.
- It does NOT mark records as replayed.
- It only reads the database and performs inference.
"""

from pathlib import Path
import sys

import joblib
import numpy as np
import pandas as pd
import tensorflow as tf

# -------------------------------------------------------------------
# Make backend available for imports
# -------------------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# -------------------------------------------------------------------
# Application imports
# -------------------------------------------------------------------

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay


# -------------------------------------------------------------------
# Paths
# -------------------------------------------------------------------

PROJECT_DIR = BACKEND_DIR.parent

MODEL_DIR = PROJECT_DIR / "forecasting" / "models"

MODEL_PATH = MODEL_DIR / "final_lstm_model.keras"
FEATURE_SCALER_PATH = MODEL_DIR / "final_feature_scaler.pkl"
TARGET_SCALER_PATH = MODEL_DIR / "final_target_scaler.pkl"


# -------------------------------------------------------------------
# Configuration
# -------------------------------------------------------------------

SEQUENCE_LENGTH = 24

FEATURE_COLUMNS = [
    "hourly_demand_mw",
    "hour",
    "day_of_week",
    "month",
    "is_weekend",
]


# -------------------------------------------------------------------
# Utility functions
# -------------------------------------------------------------------

def check_model_files():
    """Check that all required model artifacts exist."""

    print(">> Checking model files...")

    required_files = [
        MODEL_PATH,
        FEATURE_SCALER_PATH,
        TARGET_SCALER_PATH,
    ]

    missing_files = []

    for file_path in required_files:
        if not file_path.exists():
            missing_files.append(file_path)

    if missing_files:
        print("\nERROR: The following model files are missing:")

        for file_path in missing_files:
            print(f"  - {file_path}")

        raise FileNotFoundError(
            "One or more required model files are missing."
        )

    print(">> Model files: PASSED")


# -------------------------------------------------------------------

def load_model():
    """Load the trained LSTM model."""

    print("\n>> Loading LSTM model...")

    model = tf.keras.models.load_model(MODEL_PATH)

    print(">> LSTM model loaded.")

    return model


# -------------------------------------------------------------------

def load_scalers():
    """
    Load the feature and target StandardScaler objects.

    IMPORTANT:
    The scalers were saved using joblib, so they must be loaded
    using joblib.load(), not pickle.load().
    """

    print("\n>> Loading scalers...")

    feature_scaler = joblib.load(FEATURE_SCALER_PATH)

    target_scaler = joblib.load(TARGET_SCALER_PATH)

    print(">> Feature scaler loaded.")
    print(">> Target scaler loaded.")

    return feature_scaler, target_scaler


# -------------------------------------------------------------------

def load_replayed_data():
    """
    Load replayed observations from PostgreSQL.

    Only records where is_replayed=True are considered.
    """

    print("\n>> Loading replayed observations from PostgreSQL...")

    session = SessionLocal()

    try:
        records = (
            session.query(HistoricalReplay)
            .filter(HistoricalReplay.is_replayed.is_(True))
            .order_by(HistoricalReplay.source_timestamp.asc())
            .all()
        )

        if not records:
            raise ValueError(
                "No replayed observations are currently available."
            )

        data = []

        for record in records:
            data.append(
                {
                    "source_timestamp": record.source_timestamp,
                    "hourly_demand_mw": float(record.demand_mw),
                }
            )

        df = pd.DataFrame(data)

    finally:
        session.close()

    print(f">> Replayed observations found: {len(df)}")

    return df


# -------------------------------------------------------------------

def prepare_features(df):
    """
    Construct the five features used by the final LSTM.

    Features:
        1. hourly_demand_mw
        2. hour
        3. day_of_week
        4. month
        5. is_weekend
    """

    df = df.copy()

    # Ensure timestamp is datetime
    df["source_timestamp"] = pd.to_datetime(
        df["source_timestamp"]
    )

    # Calendar features
    df["hour"] = df["source_timestamp"].dt.hour

    df["day_of_week"] = df["source_timestamp"].dt.dayofweek

    df["month"] = df["source_timestamp"].dt.month

    df["is_weekend"] = (
        df["day_of_week"] >= 5
    ).astype(int)

    return df


# -------------------------------------------------------------------

def check_continuity(df):
    """
    Verify that the latest 24 observations are exactly one hour apart.

    This prevents the LSTM from accidentally receiving a sequence
    containing a missing hourly observation.
    """

    print("\n>> Checking 24-hour sequence continuity...")

    if len(df) < SEQUENCE_LENGTH:
        raise ValueError(
            f"At least {SEQUENCE_LENGTH} replayed observations "
            f"are required. Only {len(df)} available."
        )

    # Take latest 24 observations
    latest_24 = df.tail(SEQUENCE_LENGTH).copy()

    timestamps = latest_24["source_timestamp"]

    differences = timestamps.diff().dropna()

    expected_difference = pd.Timedelta(hours=1)

    if not (differences == expected_difference).all():

        print("\nERROR: Sequence continuity check FAILED.")

        print("\nLatest timestamps:")

        for timestamp in timestamps:
            print(f"  {timestamp}")

        print("\nObserved intervals:")

        for difference in differences:
            print(f"  {difference}")

        raise ValueError(
            "The latest 24 observations are not exactly "
            "one hour apart. Forecasting stopped."
        )

    print(">> 24-hour continuity check: PASSED")

    return latest_24


# -------------------------------------------------------------------

def create_lstm_input(latest_24, feature_scaler):
    """
    Convert the latest 24 observations into the exact input format
    expected by the trained LSTM.

    Final shape:
        (1, 24, 5)
    """

    print("\n>> Preparing LSTM input...")

    feature_data = latest_24[FEATURE_COLUMNS].copy()

    # Use DataFrame directly so that the scaler receives the same
    # feature names used during training.
    scaled_features = feature_scaler.transform(feature_data)

    # LSTM expects:
    # samples × timesteps × features
    X = scaled_features.reshape(
        1,
        SEQUENCE_LENGTH,
        len(FEATURE_COLUMNS),
    )

    print(f">> LSTM input shape: {X.shape}")

    return X


# -------------------------------------------------------------------

def make_prediction(
    model,
    X,
    target_scaler,
):
    """Generate the next-hour demand forecast."""

    print("\n>> Running LSTM inference...")

    prediction_scaled = model.predict(
        X,
        verbose=0,
    )

    # Convert scaled prediction back to MW
    prediction_mw = target_scaler.inverse_transform(
        prediction_scaled
    )

    forecast_mw = float(prediction_mw[0, 0])

    return forecast_mw


# -------------------------------------------------------------------

def main():

    print("=" * 70)
    print("LSTM FORECAST TEST USING POSTGRESQL REPLAY DATA")
    print("=" * 70)

    # ---------------------------------------------------------------
    # 1. Check model files
    # ---------------------------------------------------------------

    check_model_files()

    # ---------------------------------------------------------------
    # 2. Load LSTM
    # ---------------------------------------------------------------

    model = load_model()

    # ---------------------------------------------------------------
    # 3. Load scalers
    # ---------------------------------------------------------------

    feature_scaler, target_scaler = load_scalers()

    # ---------------------------------------------------------------
    # 4. Load replayed observations
    # ---------------------------------------------------------------

    df = load_replayed_data()

    # ---------------------------------------------------------------
    # 5. Prepare features
    # ---------------------------------------------------------------

    df = prepare_features(df)

    # ---------------------------------------------------------------
    # 6. Check latest 24-hour sequence
    # ---------------------------------------------------------------

    latest_24 = check_continuity(df)

    # ---------------------------------------------------------------
    # 7. Display input window
    # ---------------------------------------------------------------

    first_timestamp = latest_24[
        "source_timestamp"
    ].iloc[0]

    last_timestamp = latest_24[
        "source_timestamp"
    ].iloc[-1]

    print("\n>> Forecast input window:")

    print(f"   Start: {first_timestamp}")
    print(f"   End:   {last_timestamp}")

    print(
        f"   Observations: {len(latest_24)}"
    )

    # ---------------------------------------------------------------
    # 8. Create LSTM input
    # ---------------------------------------------------------------

    X = create_lstm_input(
        latest_24,
        feature_scaler,
    )

    # ---------------------------------------------------------------
    # 9. Generate forecast
    # ---------------------------------------------------------------

    forecast_mw = make_prediction(
        model,
        X,
        target_scaler,
    )

    # ---------------------------------------------------------------
    # 10. Determine forecast timestamp
    # ---------------------------------------------------------------

    latest_timestamp = latest_24[
        "source_timestamp"
    ].iloc[-1]

    forecast_timestamp = (
        latest_timestamp
        + pd.Timedelta(hours=1)
    )

    # ---------------------------------------------------------------
    # 11. Display result
    # ---------------------------------------------------------------

    print("\n" + "=" * 70)
    print("FORECAST RESULT")
    print("=" * 70)

    print(
        f"Latest observation : "
        f"{latest_timestamp}"
    )

    print(
        f"Latest demand      : "
        f"{latest_24['hourly_demand_mw'].iloc[-1]:.3f} MW"
    )

    print(
        f"Forecast timestamp  : "
        f"{forecast_timestamp}"
    )

    print(
        f"Predicted demand    : "
        f"{forecast_mw:.3f} MW"
    )

    print("=" * 70)

    print("\n>> LSTM inference completed successfully.")

    print(
        "\nNOTE: This script only reads replayed data."
    )

    print(
        "      No database records were modified."
    )


# -------------------------------------------------------------------
# Entry point
# -------------------------------------------------------------------

if __name__ == "__main__":
    main()