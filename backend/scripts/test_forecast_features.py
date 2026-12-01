from app.database.session import SessionLocal

from app.ml.preprocessing.forecast_features import (
    ForecastFeaturePipeline
)

from app.ml.preprocessing.model_input import (
    ModelInputProcessor
)

from app.services.forecast_input_service import (
    ForecastInputService
)


def main():

    db = SessionLocal()

    try:

        # -------------------------------------------------
        # 1. Create forecasting feature dataset
        # -------------------------------------------------

        df = ForecastFeaturePipeline.create_model_dataset(
            db=db,
            number_of_timestamps=10
        )

        print("\n" + "=" * 70)
        print("FORECAST FEATURE PIPELINE TEST")
        print("=" * 70)

        print(
            f"\nNumber of feature rows: {len(df)}"
        )

        print("\nFeature columns:")
        print(
            df.columns.tolist()
        )

        print("\nFeature dataset:")
        print(
            df.to_string(index=False)
        )

        print("\nMissing values:")
        print(
            df.isnull().sum()
        )

        # -------------------------------------------------
        # 2. Prepare final model input
        # -------------------------------------------------

        model_input = ModelInputProcessor.prepare(
            df
        )

        print("\n" + "=" * 70)
        print("FINAL MODEL INPUT")
        print("=" * 70)

        print(
            f"\nShape: {model_input.shape}"
        )

        print("\nModel input columns:")
        print(
            model_input.columns.tolist()
        )

        print("\nModel input:")
        print(
            model_input.to_string(index=False)
        )

        print("\nMissing values:")
        print(
            model_input.isnull().sum()
        )

        # -------------------------------------------------
        # 3. Save processed inputs to PostgreSQL
        # -------------------------------------------------

        saved_inputs = (
            ForecastInputService.save_inputs(
                db=db,
                feature_df=df
            )
        )

        print("\n" + "=" * 70)
        print("DATABASE SAVE TEST")
        print("=" * 70)

        print(
            f"\nRows saved: {len(saved_inputs)}"
        )

        print("\nSaved records:")

        for record in saved_inputs:

            print(
                f"{record.input_id} | "
                f"{record.timestamp} | "
                f"{record.total_mw}"
            )

        print("\n" + "=" * 70)
        print("TEST COMPLETED SUCCESSFULLY")
        print("=" * 70)

    except Exception as e:

        db.rollback()

        print("\n" + "=" * 70)
        print("TEST FAILED")
        print("=" * 70)

        print(f"\nError: {e}")

        raise

    finally:

        db.close()


if __name__ == "__main__":
    main()