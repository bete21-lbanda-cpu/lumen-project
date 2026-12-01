from app.models.analytics.forecast import Forecast
from app.models.reference.substation import Substation


class ForecastService:

    @staticmethod
    def create_forecast(db, forecast_data):

        substation = db.get(
            Substation,
            forecast_data.substation_id
        )

        if substation is None:
            raise ValueError("Substation does not exist.")

        forecast = Forecast(
            substation_id=forecast_data.substation_id,
            forecast_time=forecast_data.forecast_time,
            predicted_demand_mw=forecast_data.predicted_demand_mw,
            model_version=forecast_data.model_version
        )

        db.add(forecast)
        db.commit()
        db.refresh(forecast)

        return forecast

    @staticmethod
    def get_all_forecasts(db):

        return (
            db.query(Forecast)
            .order_by(Forecast.forecast_time.desc())
            .all()
        )

    @staticmethod
    def get_forecast_by_id(db, forecast_id):

        return (
            db.query(Forecast)
            .filter(
                Forecast.forecast_id == forecast_id
            )
            .first()
        )

    @staticmethod
    def get_forecasts_by_substation(
        db,
        substation_id
    ):

        return (
            db.query(Forecast)
            .filter(
                Forecast.substation_id == substation_id
            )
            .order_by(
                Forecast.forecast_time.desc()
            )
            .all()
        )

    @staticmethod
    def delete_forecast(db, forecast_id):

        forecast = (
            db.query(Forecast)
            .filter(
                Forecast.forecast_id == forecast_id
            )
            .first()
        )

        if forecast is None:
            raise ValueError("Forecast not found.")

        db.delete(forecast)
        db.commit()

        return {
            "message": "Forecast deleted successfully."
        }