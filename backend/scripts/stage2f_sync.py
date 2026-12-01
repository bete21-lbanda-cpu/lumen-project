"""Run with python -m scripts.stage2f_sync from the LUMEN backend."""
import argparse
import logging
from pathlib import Path
import time

from sqlalchemy.exc import OperationalError

from app.database.session import engine
from app.services.image_acquisition_sync import sync_completed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, required=True, help="Explicit Stage 2E spool to replicate")
    parser.add_argument("--device", default="city-south-cam")
    parser.add_argument("--follow", action="store_true")
    args = parser.parse_args()
    if engine.dialect.name != "postgresql":
        parser.error("Configure a PostgreSQL DATABASE_URL")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    cursor = 0
    while True:
        try:
            position = sync_completed(engine, args.evidence, args.device, after=cursor)
        except OperationalError:
            if not args.follow:
                parser.exit(1, "PostgreSQL unavailable. Local evidence is retained.\n")
            logging.warning("PostgreSQL unavailable. Retrying in five seconds.")
            time.sleep(5)
            continue
        if position != cursor:
            logging.info("PostgreSQL committed through local row %s", position)
            cursor = position
            continue
        if not args.follow:
            return
        time.sleep(2)


if __name__ == "__main__":
    main()
