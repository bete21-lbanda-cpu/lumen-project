import pandas as pd

from app.database.session import SessionLocal
from app.models.operational.demand_reading import DemandReading


def test_database_to_ml():

    db = SessionLocal()

    try:
        print("Connecting to PostgreSQL...")

        # Retrieve the historical demand readings
        readings = (
            db.query(
                DemandReading.timestamp,
                DemandReading.feeder_id,
                DemandReading.demand_mw
            )
            .order_by(DemandReading.timestamp)
            .all()
        )

        print(f"Retrieved {len(readings)} readings from database.")

        if not readings:
            print("ERROR: No demand readings found.")
            return

        # Convert database records to DataFrame
        df = pd.DataFrame(
            readings,
            columns=[
                "timestamp",
                "feeder_id",
                "demand_mw"
            ]
        )

        print("\nDatabase format:")
        print(df.head())

        print("\nShape:")
        print(df.shape)

        print("\nNumber of feeders:")
        print(df["feeder_id"].nunique())

        print("\nTime range:")
        print("First:", df["timestamp"].min())
        print("Last: ", df["timestamp"].max())

        # Convert long format to ML-friendly wide format
        ml_data = df.pivot(
            index="timestamp",
            columns="feeder_id",
            values="demand_mw"
        ).reset_index()

        print("\nML-ready format:")
        print(ml_data.head())

        print("\nML dataset shape:")
        print(ml_data.shape)

        print("\nMissing values in ML dataset:")
        print(ml_data.isna().sum().sum())

        print("\nDatabase-to-ML test completed successfully.")

    except Exception as e:
        print("\nERROR:")
        print(e)

    finally:
        db.close()


if __name__ == "__main__":
    test_database_to_ml()