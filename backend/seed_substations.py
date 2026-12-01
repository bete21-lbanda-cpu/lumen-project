from app.database.session import SessionLocal
from app.models.reference.substation import Substation


SUBSTATIONS = [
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


def seed_substations():
    db = SessionLocal()

    try:
        for name in SUBSTATIONS:

            existing = (
                db.query(Substation)
                .filter(Substation.name == name)
                .first()
            )

            if not existing:
                db.add(
                    Substation(
                        name=name,
                        region="Sydney",
                        status="Active"
                    )
                )

        db.commit()

        count = db.query(Substation).count()
        print(f"Substations seeded successfully. Total: {count}")

    except Exception as e:
        db.rollback()
        print(f"Error seeding substations: {e}")

    finally:
        db.close()


if __name__ == "__main__":
    seed_substations()