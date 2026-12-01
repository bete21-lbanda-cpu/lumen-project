import pandas as pd

from app.ml.preprocessing.station_replay_adapter import MODEL_STATION_ORDER


def validate_model_input(timestamps, observations):
    """
    Validate the structure and integrity of the station-level
    observations before they are passed to forecasting models.
    """

    if not isinstance(observations, pd.DataFrame):
        raise TypeError("Observations must be a pandas DataFrame.")

    if list(observations.columns) != MODEL_STATION_ORDER:
        raise ValueError(
            "Station names or station order do not match the model."
        )

    if len(timestamps) != len(observations):
        raise ValueError(
            "Timestamp count does not match observation row count."
        )

    timestamps = pd.to_datetime(timestamps)

    if timestamps.isna().any():
        raise ValueError("Timestamps contain missing values.")

    if timestamps.duplicated().any():
        raise ValueError("Duplicate timestamps detected.")

    if not timestamps.is_monotonic_increasing:
        raise ValueError("Timestamps are not in chronological order.")

    if observations.isnull().all(axis=1).any():
        print("Warning: Some timestamps have no station observations.")

    return {
        "valid": True,
        "timestamp_count": len(timestamps),
        "station_count": len(observations.columns),
        "missing_values": int(observations.isna().sum().sum()),
        "negative_values": int((observations < 0).sum().sum()),
    }