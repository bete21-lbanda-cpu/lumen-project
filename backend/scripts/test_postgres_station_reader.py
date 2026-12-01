
from app.database.session import SessionLocal
from app.ml.preprocessing.postgres_station_reader import load_station_data


def main():
    db = SessionLocal()

    try:
        result = load_station_data(db)

        print("\n========== DATABASE READER RESULTS ==========")

        print("Matrix shape:", result.matrix.shape)
        print("Station count:", len(result.matrix.columns) - 1)

        print("\nFirst five timestamps:")
        print(result.matrix["timestamp"].head())

        print("\nStation columns:")
        print(result.matrix.columns.tolist())

        print("\nMissing values per station:")
        print(result.matrix.isna().sum())

        print("\nAcquisition source counts:")
        print(result.ingestion_metadata["source"].value_counts())

        print("\nIngestion metadata sample:")
        print(result.ingestion_metadata.head())

        print("\n=============================================")

    finally:
        db.close()


if __name__ == "__main__":
    main()
