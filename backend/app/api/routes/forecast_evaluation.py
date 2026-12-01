from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.system_forecast import SystemForecast
from app.models.historical_replay import HistoricalReplay


router = APIRouter(
    prefix="/forecast-evaluation",
    tags=["Forecast Evaluation"],
)


@router.get("/")
def get_forecast_evaluation(
    db: Session = Depends(get_db),
):

    forecasts = db.execute(
        select(SystemForecast)
        .order_by(
            SystemForecast.forecast_time
        )
    ).scalars().all()


    actuals = db.execute(
        select(HistoricalReplay)
        .where(
            HistoricalReplay.is_replayed == True
        )
        .order_by(
            HistoricalReplay.source_timestamp
        )
    ).scalars().all()


    actual_by_timestamp = {
        actual.source_timestamp:
            float(actual.demand_mw)
        for actual in actuals
    }


    evaluated = []

    model_versions = sorted({forecast.model_version for forecast in forecasts})


    for forecast in forecasts:

        actual = actual_by_timestamp.get(
            forecast.forecast_time
        )


        if actual is None:
            continue


        predicted = float(
            forecast.predicted_demand_mw
        )


        error = (
            actual -
            predicted
        )


        absolute_error = abs(
            error
        )


        if actual != 0:

            ape = (
                absolute_error /
                abs(actual)
            ) * 100

        else:

            ape = None


        evaluated.append({

            "forecast_id":
                forecast.system_forecast_id,

            "forecast_time":
                forecast.forecast_time,

            "actual_mw":
                round(
                    actual,
                    3
                ),

            "predicted_mw":
                round(
                    predicted,
                    3
                ),

            "error_mw":
                round(
                    error,
                    3
                ),

            "absolute_error_mw":
                round(
                    absolute_error,
                    3
                ),

            "ape_percent":
                round(
                    ape,
                    3
                )
                if ape is not None
                else None,

        })


    if not evaluated:

        return {

            "model_versions": model_versions,
            "evaluation_start": None,
            "evaluation_end": None,

            "forecast_count":
                len(forecasts),

            "evaluated_count":
                0,

            "mae_mw":
                None,

            "rmse_mw":
                None,

            "mape_percent":
                None,

            "latest":
                None,

            "results":
                [],

        }


    errors = [
        result["error_mw"]
        for result in evaluated
    ]


    absolute_errors = [
        result["absolute_error_mw"]
        for result in evaluated
    ]


    percentage_errors = [
        result["ape_percent"]
        for result in evaluated
        if result["ape_percent"]
        is not None
    ]


    mae = (
        sum(
            absolute_errors
        )
        /
        len(
            absolute_errors
        )
    )


    rmse = (
        sum(
            error ** 2
            for error in errors
        )
        /
        len(
            errors
        )
    ) ** 0.5


    mape = (
        sum(
            percentage_errors
        )
        /
        len(
            percentage_errors
        )
        if percentage_errors
        else None
    )


    latest = evaluated[-1]


    return {

        "model_versions": model_versions,
        "evaluation_start": evaluated[0]["forecast_time"],
        "evaluation_end": evaluated[-1]["forecast_time"],

        "forecast_count":
            len(forecasts),

        "evaluated_count":
            len(evaluated),

        "mae_mw":
            round(
                mae,
                3
            ),

        "rmse_mw":
            round(
                rmse,
                3
            ),

        "mape_percent":
            round(
                mape,
                3
            )
            if mape is not None
            else None,

        "latest":
            latest,

        "results":
            evaluated,

    }
