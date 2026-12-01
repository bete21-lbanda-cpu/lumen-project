
from app.database.session import SessionLocal
from app.ml.services.replay_input_service import (
    get_model_replay_input,
)


def main():
    db = SessionLocal()

    try:
        result = get_model_replay_input(db)

        print("Dataset:", result["dataset_id"])
        print("Observation shape:", result["observations"].shape)
        print("Station count:", len(result["station_order"]))
        print("Timestamp count:", len(result["timestamps"]))
        print("Missing values:", result["audit"]["missing_values"])

        assert result["observations"].shape == (35040, 31)
        assert len(result["station_order"]) == 31
        assert len(result["timestamps"]) == 35040

        print("\nModel input service passed.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
