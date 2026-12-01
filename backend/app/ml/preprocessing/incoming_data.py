import pandas as pd
from sqlalchemy.orm import Session

from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


class IncomingDataProcessor:

    @staticmethod
    def get_latest_timestamps(
        db: Session,
        number_of_timestamps: int = 10
    ):
        """Get the latest incoming timestamps."""

        rows = (
            db.query(DemandReading.timestamp)
            .distinct()
            .order_by(DemandReading.timestamp.desc())
            .limit(number_of_timestamps)
            .all()
        )

        if not rows:
            raise ValueError(
                "No demand readings found in PostgreSQL."
            )

        return [row[0] for row in rows]

    @staticmethod
    def get_demand_data(
        db: Session,
        timestamps
    ) -> pd.DataFrame:
        """Retrieve all substation readings for the given timestamps."""

        records = (
            db.query(
                DemandReading.timestamp,
                DemandReading.demand_mw,
                Substation.substation_id,
                Substation.name.label("substation_name")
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
                DemandReading.timestamp.in_(timestamps)
            )
            .order_by(
                DemandReading.timestamp.asc(),
                Substation.substation_id.asc()
            )
            .all()
        )

        if not records:
            raise ValueError(
                "No demand readings found for the selected timestamps."
            )

        df = pd.DataFrame(
            records,
            columns=[
                "timestamp",
                "demand_mw",
                "substation_id",
                "substation_name"
            ]
        )

        df["timestamp"] = pd.to_datetime(
            df["timestamp"]
        )

        df["demand_mw"] = pd.to_numeric(
            df["demand_mw"],
            errors="coerce"
        )

        return df

    @staticmethod
    def create_total_demand(
        df: pd.DataFrame
    ) -> pd.DataFrame:
        """Calculate aggregate demand across all substations."""

        total_df = (
            df.groupby("timestamp", as_index=False)
            ["demand_mw"]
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

        return total_df

    @staticmethod
    def process(
        db: Session,
        number_of_timestamps: int = 10
    ) -> pd.DataFrame:

        timestamps = (
            IncomingDataProcessor.get_latest_timestamps(
                db=db,
                number_of_timestamps=number_of_timestamps
            )
        )

        raw_df = IncomingDataProcessor.get_demand_data(
            db=db,
            timestamps=timestamps
        )

        total_df = IncomingDataProcessor.create_total_demand(
            raw_df
        )

        return total_df