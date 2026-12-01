from app.database.session import SessionLocal

from app.ml.preprocessing.incoming_data import (
    IncomingDataProcessor
)

from app.ml.preprocessing.time_features import (
    TimeFeatureProcessor
)


def main():

    db = SessionLocal()

    try:

        df = IncomingDataProcessor.process(
            db=db,
            number_of_timestamps=10
        )

        df = TimeFeatureProcessor.create_features(
            df
        )

        print("\n" + "=" * 60)
        print("TIME FEATURE PROCESSING TEST")
        print("=" * 60)

        print("\nColumns:")
        print(df.columns.tolist())

        print("\nProcessed data:")
        print(df.to_string(index=False))

        print("\nData types:")
        print(df.dtypes)

        print("\nMissing values:")
        print(df.isnull().sum())

        print("\n" + "=" * 60)

    finally:
        db.close()


if __name__ == "__main__":
    main()