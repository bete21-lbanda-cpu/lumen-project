from app.database.session import SessionLocal
from app.ml.services.replay_input_service import get_model_replay_input
from app.ml.services.model_input_validator import validate_model_input


def main():
    db = SessionLocal()

    try:
        result = get_model_replay_input(db)

        audit = validate_model_input(
            result["timestamps"],
            result["observations"]
        )

        print("\nMODEL INPUT VALIDATION")
        print("----------------------")
        for key, value in audit.items():
            print(f"{key}: {value}")

        assert audit["valid"] is True
        assert audit["timestamp_count"] == 35040
        assert audit["station_count"] == 31

        print("\nModel input validation passed.")

    finally:
        db.close()


if __name__ == "__main__":
    main()