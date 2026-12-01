from pathlib import Path

from app.ml.preprocessing.hourly_pipeline import (
    HourlyDemandPipeline
)


DATASET = Path(
    "../dataset/15_min_2025_Dataset.xlsx"
)


def main():

    pipeline = HourlyDemandPipeline(
        imputation_method="ffill"
    )

    cleaned_15min, hourly, report = (
        pipeline.run(DATASET)
    )

    print("\n==============================")
    print("PREPROCESSING REPORT")
    print("==============================")

    for key, value in report.items():
        print(f"{key}: {value}")

    print("\n==============================")
    print("HOURLY DATA")
    print("==============================")

    print(
        hourly.head(10).to_string(
            index=False
        )
    )

    print("\n==============================")
    print("HOURLY DATASET SHAPE")
    print("==============================")

    print(hourly.shape)

    # Save the processed hourly dataset
    output = Path(
        "data/processed/hourly_2025_processed.csv"
    )

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    hourly.to_csv(
        output,
        index=False
    )

    print(
        f"\nSaved processed data to: {output}"
    )


if __name__ == "__main__":
    main()