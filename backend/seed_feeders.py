from app.database.session import SessionLocal
from app.models.reference.substation import Substation
from app.models.reference.feeder import Feeder


FEEDERS = [
    "Auburn 33_11kV",
    "Bankstown 132_11kV",
    "Blakehurst 33_11kV",
    "Campsie 33_11kV",
    "Castle Cove 132_11kV",
    "City South 132_11kV",
    "Clovelly 132_11kV",
    "Cronulla 132_11kV",
    "Crows Nest 132_11kV",
    "Dalley St 132_11kV",
    "Dee Why West 33_11kV",
    "Gore Hill 33_11kV",
    "Hornsby 132_11kV",
    "Killarney 33_11kV",
    "Maroubra 132_11kV",
    "Mascot 33_11kV",
    "Meadowbank 132_11kV",
    "Menai 132_11kV",
    "Miranda 33_11kV",
    "Mortdale 33_11kV",
    "Mosman 132_11kV",
    "Narrabeen 33_11kV",
    "North Sydney 132_11kV",
    "Paddington 33_11kV",
    "Pennant Hills 132_11kV",
    "Potts Hill 132_11kV",
    "Pymble 33_11kV",
    "Revesby 132_11kV",
    "Rose Bay 132_11kV",
    "Sefton 132_11kV",
    "Surry Hills 33_11kV",
]


def seed_feeders():
    db = SessionLocal()

    try:
        for feeder_name in FEEDERS:

            substation = (
                db.query(Substation)
                .filter(Substation.name == feeder_name)
                .first()
            )

            if not substation:
                print(f"Substation not found: {feeder_name}")
                continue

            existing = (
                db.query(Feeder)
                .filter(
                    Feeder.substation_id == substation.substation_id
                )
                .first()
            )

            if existing:
                continue

            voltage_level = feeder_name.split()[-1]

            feeder = Feeder(
                substation_id=substation.substation_id,
                feeder_name=feeder_name,
                voltage_level=voltage_level,
                monitoring_source="Historical",
                status="Active"
            )

            db.add(feeder)

        db.commit()

        count = db.query(Feeder).count()
        print(f"Feeders seeded successfully. Total: {count}")

    except Exception as e:
        db.rollback()
        print(f"Error seeding feeders: {e}")

    finally:
        db.close()


if __name__ == "__main__":
    seed_feeders()