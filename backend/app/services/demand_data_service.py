from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


class DemandDataService:

    @staticmethod
    def get_raw_readings(
        db: Session,
        start_time: Optional[datetime] = None,
        end_time: Optional[datetime] = None,
        substation_id: Optional[int] = None
    ):
        """
        Retrieve raw demand readings from PostgreSQL.

        The data is intentionally returned without cleaning or
        feature engineering. Those operations belong to the
        preprocessing pipeline.
        """

        query = (
            db.query(
                DemandReading.reading_id,
                DemandReading.timestamp,
                DemandReading.demand_mw,
                DemandReading.source,
                DemandReading.confidence,
                DemandReading.validation_status,
                Feeder.feeder_id,
                Feeder.feeder_name,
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
        )

        if start_time is not None:
            query = query.filter(
                DemandReading.timestamp >= start_time
            )

        if end_time is not None:
            query = query.filter(
                DemandReading.timestamp <= end_time
            )

        if substation_id is not None:
            query = query.filter(
                Substation.substation_id == substation_id
            )

        return (
            query
            .order_by(DemandReading.timestamp.asc())
            .all()
        )