import asyncio
from datetime import datetime, timezone

from sqlalchemy import select

from app.database.session import SessionLocal
from app.models.historical_replay import HistoricalReplay


class ReplayController:

    running = False
    task = None

    @classmethod
    async def run(cls, interval_seconds: int = 5):
        """
        Release one historical hourly observation at a time.

        interval_seconds controls how quickly historical
        observations are replayed in real time.
        """

        if cls.running:
            return

        cls.running = True

        try:
            while cls.running:

                db = SessionLocal()

                try:
                    observation = db.execute(
                        select(HistoricalReplay)
                        .where(
                            HistoricalReplay.is_replayed == False
                        )
                        .order_by(
                            HistoricalReplay.source_timestamp.asc()
                        )
                        .limit(1)
                    ).scalar_one_or_none()

                    if observation is None:
                        cls.running = False
                        break

                    observation.is_replayed = True
                    observation.replayed_at = (
                        datetime.now(timezone.utc)
                    )

                    db.commit()

                    print(
                        f"Replay released: "
                        f"{observation.source_timestamp} | "
                        f"{observation.demand_mw} MW"
                    )

                finally:
                    db.close()

                await asyncio.sleep(interval_seconds)

        finally:
            cls.running = False

    @classmethod
    def stop(cls):
        cls.running = False

    @classmethod
    def status(cls):
        return {
            "running": cls.running
        }