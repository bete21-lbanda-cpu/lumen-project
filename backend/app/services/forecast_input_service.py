from sqlalchemy.orm import Session

from app.models.analytics.forecast_input import ForecastInput


class ForecastInputService:

    @staticmethod
    def save_inputs(
        db: Session,
        feature_df
    ):
        """
        Save model-ready forecasting inputs to PostgreSQL.
        """

        records = []

        for _, row in feature_df.iterrows():

            record = ForecastInput(
                timestamp=row["Time"],
                total_mw=row["Total_MW"],
                hour=int(row["hour"]),
                day_of_week=int(row["day_of_week"]),
                month=int(row["month"]),
                is_weekend=int(row["is_weekend"]),
                lag_1=row["lag_1"],
                lag_2=row["lag_2"],
                lag_4=row["lag_4"],
                lag_96=row["lag_96"],
                lag_672=row["lag_672"]
            )

            records.append(record)

        db.add_all(records)
        db.commit()

        for record in records:
            db.refresh(record)

        return records

    @staticmethod
    def get_all_inputs(db: Session):

        return (
            db.query(ForecastInput)
            .order_by(
                ForecastInput.timestamp.asc()
            )
            .all()
        )