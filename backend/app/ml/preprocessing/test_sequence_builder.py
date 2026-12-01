from pathlib import Path

import pandas as pd

from app.ml.preprocessing.sequence_builder import (
    TimeSeriesSequenceBuilder
)


INPUT_FILE = Path(
    "data/processed/hourly_2025_features.csv"
)


def main():

    df = pd.read_csv(
        INPUT_FILE,
        parse_dates=["hour_timestamp"]
    )

    # TEMPORARY feature configuration.
    #
    # IMPORTANT:
    # These are candidate features only.
    # We will replace them with the exact
    # feature list used by the trained
    # 168-hour LSTM when we obtain the
    # original training files.

    feature_columns = [
        "hourly_demand_mw",
        "hour",
        "day_of_week",
        "month",
        "is_weekend",
        "lag_24",
        "lag_168",
    ]

    builder = TimeSeriesSequenceBuilder(
        feature_columns=feature_columns,
        target_column="hourly_demand_mw",

        # TEMPORARY.
        # The actual input sequence length
        # will be confirmed from the trained model.
        input_sequence_length=24,

        # FINAL FORECAST HORIZON
        forecast_horizon=168,
    )

    X, y, timestamps, report = (
        builder.build(df)
    )

    print("\n==============================")
    print("SEQUENCE BUILD REPORT")
    print("==============================")

    for key, value in report.items():
        print(f"{key}: {value}")

    print("\n==============================")
    print("FIRST INPUT SEQUENCE")
    print("==============================")

    print(X[0])

    print("\n==============================")
    print("FIRST TARGET")
    print("==============================")

    print(y[0])

    print("\n==============================")
    print("FIRST FORECAST START")
    print("==============================")

    print(timestamps[0])


if __name__ == "__main__":
    main()