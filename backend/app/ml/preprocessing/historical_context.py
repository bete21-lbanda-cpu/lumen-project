import pandas as pd
from sqlalchemy.orm import Session

from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


class HistoricalContextProcessor:

    @staticmethod
    def get_historical_total_demand(
        db: Session,
        earliest_timestamp,
        number_of_rows: int = 672
    ) -> pd.DataFrame:
        """
        Retrieve historical system demand before the incoming data.

        The historical values are used only to calculate lag features.
        """

        records = (
            db.query(
                DemandReading.timestamp,
                DemandReading.demand_mw
            )
            .join(
                Feeder,
                DemandReading.feeder_id == Feeder.feeder_id
            )
            .join(
                Substation,
                Feeder.substation_id == Substation.substation_id
            )
            .filter(
                DemandReading.timestamp < earliest_timestamp
            )
            .order_by(
                DemandReading.timestamp.desc()
            )
            .all()
        )

        if not records:
            raise ValueError(
                "No historical readings were found."
            )

        raw_df = pd.DataFrame(
            records,
            columns=[
                "timestamp",
                "demand_mw"
            ]
        )

        raw_df["timestamp"] = pd.to_datetime(
            raw_df["timestamp"]
        )

        raw_df["demand_mw"] = pd.to_numeric(
            raw_df["demand_mw"],
            errors="coerce"
        )

        total_df = (
            raw_df.groupby(
                "timestamp",
                as_index=False
            )["demand_mw"]
            .sum()
            .rename(
                columns={
                    "timestamp": "Time",
                    "demand_mw": "Total_MW"
                }
            )
            .sort_values("Time")
            .reset_index(drop=True)
        )

        return total_df.tail(
            number_of_rows
        )