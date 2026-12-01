from pathlib import Path

import pandas as pd

from app.ml.preprocessing.feature_engineering import (
    HourlyFeatureEngineer
)


INPUT_FILE = Path(
    "data/processed/hourly_2025_processed.csv"
)

OUTPUT_FILE = Path(
    "data/processed/hourly_2025_features.csv"
)


def main():

    print("\n==============================")
    print("LOADING HOURLY DATA")
    print("==============================")

    df = pd.read_csv(
        INPUT_FILE,
        parse_dates=["hour_timestamp"]
    )

    print(
        f"Rows: {len(df)}"
    )

    print(
        f"Columns before: {len(df.columns)}"
    )

    engineer = HourlyFeatureEngineer(
        include_lags=True,
        include_rolling=True,
        include_cyclical=True
    )

    features = engineer.transform(df)

    print("\n==============================")
    print("FEATURE ENGINEERING COMPLETE")
    print("==============================")

    print(
        f"Rows: {len(features)}"
    )

    print(
        f"Columns after: {len(features.columns)}"
    )

    print("\nFEATURE COLUMNS:")

    for column in features.columns:
        print(f" - {column}")

    print("\n==============================")
    print("FIRST 5 ROWS")
    print("==============================")

    print(
        features.head().to_string(
            index=False
        )
    )

    # Save
    OUTPUT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    features.to_csv(
        OUTPUT_FILE,
        index=False
    )

    print(
        f"\nSaved to: {OUTPUT_FILE}"
    )

    # Report missing values created by lagging
    print("\n==============================")
    print("MISSING VALUES CREATED BY FEATURES")
    print("==============================")

    missing = (
        features
        .isna()
        .sum()
    )

    print(
        missing[
            missing > 0
        ].to_string()
    )


if __name__ == "__main__":
    main()