from app.models.operational.demand_reading import DemandReading
from app.models.reference.feeder import Feeder
from app.models.reference.substation import Substation


class DemandReadingService:

    @staticmethod
    def create_reading(db, reading_data):

        feeder = db.get(
            Feeder,
            reading_data.feeder_id
        )

        if feeder is None:
            raise ValueError("Feeder does not exist.")

        validation_status = "Accepted"

        if reading_data.confidence < 70:
            validation_status = "Flagged"

        reading = DemandReading(
            feeder_id=reading_data.feeder_id,
            timestamp=reading_data.timestamp,
            demand_mw=reading_data.demand_mw,
            source=reading_data.source,
            confidence=reading_data.confidence,
            validation_status=validation_status
        )

        db.add(reading)
        db.commit()
        db.refresh(reading)

        return reading


    @staticmethod
    def get_all_readings(db):

        return (
            db.query(DemandReading)
            .order_by(
                DemandReading.timestamp.desc()
            )
            .all()
        )


    @staticmethod
    def get_raw_readings(db, limit=200):

        readings = (
            db.query(
                DemandReading,
                Feeder,
                Substation
            )
            .join(
                Feeder,
                DemandReading.feeder_id == Feeder.feeder_id
            )
            .join(
                Substation,
                Feeder.substation_id == Substation.substation_id
            )
            .order_by(
                DemandReading.timestamp.desc()
            )
            .limit(limit)
            .all()
        )

        return [
            {
                "reading_id": reading.reading_id,
                "timestamp": reading.timestamp,
                "substation": substation.name,
                "feeder": feeder.feeder_name,
                "demand_mw": reading.demand_mw,
                "source": reading.source,
                "confidence": reading.confidence,
                "validation_status": reading.validation_status,
                "status": substation.status
            }
            for reading, feeder, substation in readings
        ]


    @staticmethod
    def get_reading_by_id(db, reading_id):

        return (
            db.query(DemandReading)
            .filter(
                DemandReading.reading_id == reading_id
            )
            .first()
        )


    @staticmethod
    def get_readings_by_feeder(db, feeder_id):

        return (
            db.query(DemandReading)
            .filter(
                DemandReading.feeder_id == feeder_id
            )
            .order_by(
                DemandReading.timestamp.desc()
            )
            .all()
        )


    @staticmethod
    def delete_reading(db, reading_id):

        reading = (
            db.query(DemandReading)
            .filter(
                DemandReading.reading_id == reading_id
            )
            .first()
        )

        if reading is None:
            raise ValueError("Reading not found.")

        db.delete(reading)
        db.commit()

        return {
            "message": "Demand reading deleted successfully."
        }
