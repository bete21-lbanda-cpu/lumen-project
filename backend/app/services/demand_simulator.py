from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.historical_replay import HistoricalReplay


def release_next_observation(db: Session):
    """
    Release the next unreplayed historical observation.

    The historical timestamp remains unchanged.
    replayed_at records the real database time when
    the observation was released.
    """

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
        return None

    observation.is_replayed = True
    observation.replayed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(observation)

    return observation