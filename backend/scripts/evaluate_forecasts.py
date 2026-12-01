"""
Evaluate stored LSTM forecasts against actual replayed demand.

The script:
1. Reads forecasts from system_forecast.
2. Matches each forecast_time with the actual demand
   in historical_replay.
3. Evaluates only forecasts whose actual value has already
   been replayed.
4. Calculates error, absolute error and APE.
5. Reports MAE and MAPE for the matched forecasts.

This is an operational replay evaluation.
It is separate from the formal 2019-2024 model validation.
"""

from pathlib import Path
import sys

import pandas as pd
from sqlalchemy import select

# ---------------------------------------------------------
# PATH SETUP
# ---------------------------------------------------------

BACKEND_DIR = Path(__file__).resolve().parents[1]

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

# ---------------------------------------------------------
# DATABASE IMPORTS
# ---------------------------------------------------------

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay
from app.models.system_forecast import SystemForecast


# ---------------------------------------------------------
# MAIN EVALUATION
# ---------------------------------------------------------

def main():

    db = SessionLocal()

    try:

        # -------------------------------------------------
        # GET ALL FORECASTS
        # -------------------------------------------------

        forecasts = db.execute(
            select(SystemForecast)
            .order_by(SystemForecast.forecast_time)
        ).scalars().all()

        if not forecasts:
            print("No forecasts found in system_forecast.")
            return

        # -------------------------------------------------
        # GET ALL REPLAYED ACTUAL VALUES
        # -------------------------------------------------

        actuals = db.execute(
            select(HistoricalReplay)
            .where(HistoricalReplay.is_replayed.is_(True))
            .order_by(HistoricalReplay.source_timestamp)
        ).scalars().all()

        if not actuals:
            print("No replayed actual observations found.")
            return

        # -------------------------------------------------
        # CREATE ACTUAL LOOKUP
        # -------------------------------------------------

        actual_lookup = {
            row.source_timestamp: float(row.demand_mw)
            for row in actuals
        }

        # -------------------------------------------------
        # MATCH FORECASTS WITH ACTUALS
        # -------------------------------------------------

        evaluation_rows = []

        for forecast in forecasts:

            forecast_time = forecast.forecast_time

            # Only evaluate when actual has arrived
            if forecast_time not in actual_lookup:
                continue

            predicted = float(forecast.predicted_demand_mw)
            actual = actual_lookup[forecast_time]

            error = actual - predicted
            absolute_error = abs(error)

            if actual != 0:
                ape = (absolute_error / abs(actual)) * 100
            else:
                ape = None

            evaluation_rows.append(
                {
                    "forecast_id": forecast.system_forecast_id,
                    "forecast_time": forecast_time,
                    "actual_mw": actual,
                    "predicted_mw": predicted,
                    "error_mw": error,
                    "absolute_error_mw": absolute_error,
                    "ape_percent": ape,
                }
            )

        # -------------------------------------------------
        # NO MATCHED FORECASTS
        # -------------------------------------------------

        if not evaluation_rows:

            print("No forecasts can be evaluated yet.")
            print(
                "The forecasts exist, but their corresponding "
                "actual observations have not been replayed yet."
            )

            return

        # -------------------------------------------------
        # DATAFRAME
        # -------------------------------------------------

        df = pd.DataFrame(evaluation_rows)

        # -------------------------------------------------
        # ROUND VALUES FOR DISPLAY
        # -------------------------------------------------

        display_df = df.copy()

        numeric_columns = [
            "actual_mw",
            "predicted_mw",
            "error_mw",
            "absolute_error_mw",
            "ape_percent",
        ]

        display_df[numeric_columns] = display_df[numeric_columns].round(3)

        # -------------------------------------------------
        # DISPLAY RESULTS
        # -------------------------------------------------

        print()
        print("=" * 90)
        print("LSTM FORECAST VS ACTUAL EVALUATION")
        print("=" * 90)

        print()
        print(display_df.to_string(index=False))

        # -------------------------------------------------
        # METRICS
        # -------------------------------------------------

        mae = df["absolute_error_mw"].mean()

        valid_ape = df["ape_percent"].dropna()

        if len(valid_ape) > 0:
            mape = valid_ape.mean()
        else:
            mape = None

        rmse = (
            (df["error_mw"] ** 2).mean()
        ) ** 0.5

        # -------------------------------------------------
        # SUMMARY
        # -------------------------------------------------

        print()
        print("-" * 90)
        print("EVALUATION SUMMARY")
        print("-" * 90)

        print(f"Forecasts stored       : {len(forecasts)}")
        print(f"Actuals replayed       : {len(actuals)}")
        print(f"Forecasts evaluated    : {len(df)}")

        print()
        print(f"MAE                    : {mae:.3f} MW")
        print(f"RMSE                   : {rmse:.3f} MW")

        if mape is not None:
            print(f"MAPE                   : {mape:.3f}%")
        else:
            print("MAPE                   : N/A")

        print("-" * 90)

        # -------------------------------------------------
        # MOST RECENT FORECAST
        # -------------------------------------------------

        latest = df.iloc[-1]

        print()
        print("LATEST EVALUATED FORECAST")
        print("-" * 90)

        print(f"Forecast time          : {latest['forecast_time']}")
        print(f"Actual demand          : {latest['actual_mw']:.3f} MW")
        print(f"Predicted demand       : {latest['predicted_mw']:.3f} MW")
        print(f"Error                  : {latest['error_mw']:.3f} MW")
        print(
            f"Absolute error         : "
            f"{latest['absolute_error_mw']:.3f} MW"
        )

        if pd.notna(latest["ape_percent"]):
            print(
                f"Absolute percentage error : "
                f"{latest['ape_percent']:.3f}%"
            )
        else:
            print("Absolute percentage error : N/A")

        print("=" * 90)

    except Exception as exc:

        db.rollback()

        print()
        print("ERROR DURING FORECAST EVALUATION")
        print("-" * 90)
        print(str(exc))
        print("-" * 90)

        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()