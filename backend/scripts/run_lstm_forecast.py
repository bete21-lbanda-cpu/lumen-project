from pathlib import Path
import sys
from datetime import timedelta

# ============================================================
# PROJECT PATH
# ============================================================

# The script is located in:
# backend/scripts/run_lstm_forecast.py
#
# parents[1] therefore points to:
# backend/

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent

# Make sure Python can find the "app" package.
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


# ============================================================
# STANDARD / THIRD-PARTY IMPORTS
# ============================================================

import joblib
import pandas as pd
from sqlalchemy import select


# ============================================================
# APPLICATION IMPORTS
# ============================================================

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay
from app.models.system_forecast import SystemForecast


# ============================================================
# MODEL FILE LOCATIONS
# ============================================================

MODEL_DIR = PROJECT_ROOT / "forecasting" / "models"

MODEL_FILE = MODEL_DIR / "final_lstm_model.keras"

FEATURE_SCALER_FILE = (
    MODEL_DIR / "final_feature_scaler.pkl"
)

TARGET_SCALER_FILE = (
    MODEL_DIR / "final_target_scaler.pkl"
)


# ============================================================
# CONSTANTS
# ============================================================

SEQUENCE_LENGTH = 24

MODEL_VERSION = "LSTM_final_v1"

FEATURE_COLUMNS = [
    "hourly_demand_mw",
    "hour",
    "day_of_week",
    "month",
    "is_weekend",
]


# ============================================================
# LOAD MODEL AND SCALERS
# ============================================================

def load_model_and_scalers():
    """
    Load the trained LSTM model and the two scalers used
    during model training.
    """

    print("\nLoading LSTM model and preprocessing artifacts...")

    # --------------------------------------------------------
    # Check model files before attempting to load them.
    # --------------------------------------------------------

    if not MODEL_FILE.exists():
        raise FileNotFoundError(
            f"\nLSTM model not found:\n{MODEL_FILE}"
        )

    if not FEATURE_SCALER_FILE.exists():
        raise FileNotFoundError(
            f"\nFeature scaler not found:\n"
            f"{FEATURE_SCALER_FILE}"
        )

    if not TARGET_SCALER_FILE.exists():
        raise FileNotFoundError(
            f"\nTarget scaler not found:\n"
            f"{TARGET_SCALER_FILE}"
        )

    # TensorFlow is only imported here so that the rest of the
    # script can be checked without unnecessarily loading it.
    from tensorflow.keras.models import load_model

    # --------------------------------------------------------
    # Load trained LSTM
    # --------------------------------------------------------

    model = load_model(MODEL_FILE)

    # --------------------------------------------------------
    # Load scalers
    #
    # IMPORTANT:
    # These files were saved using joblib, not pickle.
    # --------------------------------------------------------

    feature_scaler = joblib.load(
        FEATURE_SCALER_FILE
    )

    target_scaler = joblib.load(
        TARGET_SCALER_FILE
    )

    print("LSTM model loaded successfully.")
    print("Feature scaler loaded successfully.")
    print("Target scaler loaded successfully.")

    return (
        model,
        feature_scaler,
        target_scaler,
    )


# ============================================================
# GET LATEST 24 REPLAYED OBSERVATIONS
# ============================================================

def get_latest_24_observations(db):
    """
    Retrieve the latest 24 observations that have already
    been replayed into the database.

    The database query initially returns newest -> oldest.
    The result is reversed so the LSTM receives:

        oldest -> newest
    """

    stmt = (
        select(HistoricalReplay)
        .where(
            HistoricalReplay.is_replayed.is_(True)
        )
        .order_by(
            HistoricalReplay.source_timestamp.desc()
        )
        .limit(SEQUENCE_LENGTH)
    )

    records = db.execute(stmt).scalars().all()

    # --------------------------------------------------------
    # Check that enough data exists.
    # --------------------------------------------------------

    if len(records) < SEQUENCE_LENGTH:

        raise ValueError(
            f"\nOnly {len(records)} replayed observations "
            f"are available.\n"
            f"The LSTM requires at least "
            f"{SEQUENCE_LENGTH} consecutive hourly "
            f"observations."
        )

    # --------------------------------------------------------
    # Reverse:
    #
    # newest -> oldest
    #
    # becomes:
    #
    # oldest -> newest
    # --------------------------------------------------------

    records = list(reversed(records))

    # --------------------------------------------------------
    # Convert database records into DataFrame.
    # --------------------------------------------------------

    df = pd.DataFrame(
        [
            {
                "timestamp": record.source_timestamp,
                "demand_mw": float(record.demand_mw),
            }
            for record in records
        ]
    )

    return df


# ============================================================
# CHECK 24-HOUR CONTINUITY
# ============================================================

def check_24_hour_continuity(df):
    """
    Confirm that every observation in the 24-hour window
    is exactly one hour apart.

    This prevents the LSTM from receiving a sequence such as:

        20:00
        21:00
        23:00

    where 22:00 is missing.
    """

    timestamps = pd.to_datetime(
        df["timestamp"]
    )

    differences = (
        timestamps.diff()
        .dropna()
    )

    expected_interval = pd.Timedelta(hours=1)

    if not (
        differences == expected_interval
    ).all():

        print(
            "\nERROR: The 24-hour input window "
            "is not continuous."
        )

        print("\nRetrieved timestamps:")

        print(
            df["timestamp"].to_string(
                index=False
            )
        )

        raise ValueError(
            "\nThe latest 24 replayed observations "
            "are not exactly one hour apart."
        )

    print(
        "24-hour continuity check: PASSED"
    )


# ============================================================
# BUILD LSTM FEATURES
# ============================================================

def build_features(df):
    """
    Build exactly the five features used when training
    the final LSTM model.
    """

    timestamps = pd.to_datetime(
        df["timestamp"]
    )

    feature_df = pd.DataFrame(
        {
            "hourly_demand_mw":
                df["demand_mw"].astype(float),

            "hour":
                timestamps.dt.hour,

            "day_of_week":
                timestamps.dt.dayofweek,

            "month":
                timestamps.dt.month,

            "is_weekend":
                (
                    timestamps.dt.dayofweek >= 5
                ).astype(int),
        }
    )

    # --------------------------------------------------------
    # Explicitly enforce the training feature order.
    # --------------------------------------------------------

    feature_df = feature_df[
        FEATURE_COLUMNS
    ]

    return feature_df


# ============================================================
# GENERATE LSTM FORECAST
# ============================================================

def generate_forecast(
    model,
    feature_scaler,
    target_scaler,
    df,
):
    """
    Convert the latest 24 observations into the exact input
    format expected by the trained LSTM and generate the
    next-hour demand forecast.
    """

    # --------------------------------------------------------
    # Build features.
    # --------------------------------------------------------

    feature_df = build_features(df)

    # --------------------------------------------------------
    # Scale using the training feature scaler.
    #
    # Passing the DataFrame preserves feature names and order.
    # --------------------------------------------------------

    scaled_features = (
        feature_scaler.transform(
            feature_df
        )
    )

    # --------------------------------------------------------
    # LSTM input shape:
    #
    # (samples, timesteps, features)
    #
    # Here:
    #
    # samples   = 1
    # timesteps = 24
    # features  = 5
    # --------------------------------------------------------

    X = scaled_features.reshape(
        1,
        SEQUENCE_LENGTH,
        len(FEATURE_COLUMNS),
    )

    print(
        f"LSTM input shape: {X.shape}"
    )

    # --------------------------------------------------------
    # Generate prediction.
    # --------------------------------------------------------

    prediction_scaled = model.predict(
        X,
        verbose=0,
    )

    # --------------------------------------------------------
    # Convert prediction back to MW using the target scaler.
    # --------------------------------------------------------

    prediction = (
        target_scaler.inverse_transform(
            prediction_scaled
        )
    )

    predicted_demand = float(
        prediction[0][0]
    )

    return predicted_demand


# ============================================================
# CHECK FOR EXISTING FORECAST
# ============================================================

def get_existing_forecast(
    db,
    input_end_time,
):
    """
    Check whether this exact 24-hour input window has already
    generated a forecast.

    input_end_time uniquely identifies the rolling input
    window for our current forecasting design.
    """

    stmt = (
        select(SystemForecast)
        .where(
            SystemForecast.input_end_time
            == input_end_time
        )
    )

    return db.execute(
        stmt
    ).scalar_one_or_none()


# ============================================================
# SAVE FORECAST
# ============================================================

def save_forecast(
    db,
    predicted_demand,
    input_end_time,
):
    """
    Save a forecast only if this input window has not already
    been processed.
    """

    forecast_time = (
        input_end_time
        + timedelta(hours=1)
    )

    # --------------------------------------------------------
    # DUPLICATE CHECK
    # --------------------------------------------------------

    existing_forecast = get_existing_forecast(
        db,
        input_end_time,
    )

    if existing_forecast is not None:

        print(
            "\nForecast already exists."
        )

        print(
            f"Input end time     : "
            f"{existing_forecast.input_end_time}"
        )

        print(
            f"Forecast time      : "
            f"{existing_forecast.forecast_time}"
        )

        print(
            f"Existing prediction: "
            f"{float(existing_forecast.predicted_demand_mw):.3f} MW"
        )

        print(
            f"Database ID        : "
            f"{existing_forecast.system_forecast_id}"
        )

        return (
            existing_forecast,
            False,
        )

    # --------------------------------------------------------
    # CREATE NEW FORECAST
    # --------------------------------------------------------

    forecast = SystemForecast(
        forecast_time=forecast_time,
        predicted_demand_mw=predicted_demand,
        model_version=MODEL_VERSION,
        input_end_time=input_end_time,
    )

    db.add(forecast)

    db.commit()

    db.refresh(forecast)

    return (
        forecast,
        True,
    )


# ============================================================
# MAIN FORECASTING PROCESS
# ============================================================

def main():

    print("=" * 60)
    print("LSTM SYSTEM DEMAND FORECAST ENGINE")
    print("=" * 60)

    # --------------------------------------------------------
    # 1. Load model and scalers
    # --------------------------------------------------------

    (
        model,
        feature_scaler,
        target_scaler,
    ) = load_model_and_scalers()

    # --------------------------------------------------------
    # 2. Open database session
    # --------------------------------------------------------

    db = SessionLocal()

    try:

        # ----------------------------------------------------
        # 3. Retrieve latest 24 replayed observations
        # ----------------------------------------------------

        df = get_latest_24_observations(
            db
        )

        print(
            "\nForecast input window:"
        )

        print(
            f"Start: "
            f"{df['timestamp'].iloc[0]}"
        )

        print(
            f"End:   "
            f"{df['timestamp'].iloc[-1]}"
        )

        print(
            f"Observations: "
            f"{len(df)}"
        )

        # ----------------------------------------------------
        # 4. Check exact hourly continuity
        # ----------------------------------------------------

        check_24_hour_continuity(
            df
        )

        # ----------------------------------------------------
        # 5. Identify input end time
        # ----------------------------------------------------

        input_end_time = pd.to_datetime(
            df["timestamp"].iloc[-1]
        )

        forecast_time = (
            input_end_time
            + timedelta(hours=1)
        )

        # ----------------------------------------------------
        # 6. Check whether this window was already processed
        # ----------------------------------------------------

        existing_forecast = (
            get_existing_forecast(
                db,
                input_end_time,
            )
        )

        if existing_forecast is not None:

            print(
                "\n" + "=" * 60
            )

            print(
                "FORECAST ALREADY EXISTS"
            )

            print(
                "=" * 60
            )

            print(
                f"Input end time     : "
                f"{existing_forecast.input_end_time}"
            )

            print(
                f"Forecast timestamp : "
                f"{existing_forecast.forecast_time}"
            )

            print(
                f"Predicted demand   : "
                f"{float(existing_forecast.predicted_demand_mw):.3f} MW"
            )

            print(
                f"Database ID        : "
                f"{existing_forecast.system_forecast_id}"
            )

            print(
                "\nNo duplicate forecast created."
            )

            return

        # ----------------------------------------------------
        # 7. Generate new LSTM forecast
        # ----------------------------------------------------

        predicted_demand = generate_forecast(
            model,
            feature_scaler,
            target_scaler,
            df,
        )

        # ----------------------------------------------------
        # 8. Save forecast
        # ----------------------------------------------------

        forecast, created = save_forecast(
            db,
            predicted_demand,
            input_end_time,
        )

        # ----------------------------------------------------
        # 9. Display result
        # ----------------------------------------------------

        print(
            "\n" + "=" * 60
        )

        if created:
            print(
                "FORECAST GENERATED"
            )
        else:
            print(
                "FORECAST ALREADY EXISTS"
            )

        print(
            "=" * 60
        )

        print(
            f"Latest observation : "
            f"{input_end_time}"
        )

        print(
            f"Latest demand      : "
            f"{df['demand_mw'].iloc[-1]:.3f} MW"
        )

        print(
            f"Forecast timestamp : "
            f"{forecast.forecast_time}"
        )

        print(
            f"Predicted demand   : "
            f"{float(forecast.predicted_demand_mw):.3f} MW"
        )

        print(
            f"Forecast database ID: "
            f"{forecast.system_forecast_id}"
        )

        print(
            f"Model version      : "
            f"{forecast.model_version}"
        )

        if created:

            print(
                "\nNew forecast saved successfully."
            )

        else:

            print(
                "\nNo duplicate forecast created."
            )

    except Exception:

        # ----------------------------------------------------
        # Roll back any uncommitted database transaction.
        # ----------------------------------------------------

        db.rollback()

        raise

    finally:

        # ----------------------------------------------------
        # Always close database session.
        # ----------------------------------------------------

        db.close()


# ============================================================
# SCRIPT ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()