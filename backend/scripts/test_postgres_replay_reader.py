
import json

from app.database.session import SessionLocal
from app.ml.preprocessing.postgres_replay_reader import (
    load_fy2025_replay,
)


def main():
    db = SessionLocal()

    try:
        print("Reading FY2025 replay from PostgreSQL...")

        result = load_fy2025_replay(db)

        print("\n========== REPLAY READER AUDIT ==========")

        print(
            json.dumps(
                result.audit,
                indent=4,
                default=str,
            )
        )

        print("\nFirst five observations:")
        print(result.matrix.head().to_string(index=False))

        print("\nLast five observations:")
        print(result.matrix.tail().to_string(index=False))

        print("\nFinal matrix shape:")
        print(result.matrix.shape)

        print("\nReplay reader completed successfully.")

    finally:
        db.close()


if __name__ == "__main__":
    main()
