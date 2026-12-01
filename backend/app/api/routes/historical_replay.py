from typing import List
import asyncio

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.historical_replay import HistoricalReplay
from app.schemas.historical_replay import HistoricalReplayResponse
from app.services.demand_simulator import release_next_observation
from app.services.replay_controller import ReplayController


router = APIRouter(
    prefix="/historical-replay",
    tags=["Historical Replay"],
)


# ============================================================
# RECENT REPLAYED OBSERVATIONS
# ============================================================

@router.get(
    "/recent",
    response_model=List[HistoricalReplayResponse],
)
def get_recent_replayed_observations(
    limit: int = Query(
        default=24,
        ge=1,
        le=168,
    ),
    db: Session = Depends(get_db),
):
    observations = db.execute(
        select(HistoricalReplay)
        .where(
            HistoricalReplay.is_replayed == True
        )
        .order_by(
            HistoricalReplay.source_timestamp.desc()
        )
        .limit(limit)
    ).scalars().all()

    observations.reverse()

    return observations


# ============================================================
# RELEASE ONE OBSERVATION
# ============================================================

@router.post(
    "/release-next",
    response_model=HistoricalReplayResponse,
)
def release_next(
    db: Session = Depends(get_db),
):
    observation = release_next_observation(db)

    if observation is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=404,
            detail="No unreplayed historical observations remain.",
        )

    return observation


# ============================================================
# RELEASE BATCH
# ============================================================

@router.post(
    "/release-batch",
    response_model=List[HistoricalReplayResponse],
)
def release_batch(
    count: int = Query(
        default=1,
        ge=1,
        le=24,
    ),
    db: Session = Depends(get_db),
):
    observations = db.execute(
        select(HistoricalReplay)
        .where(
            HistoricalReplay.is_replayed == False
        )
        .order_by(
            HistoricalReplay.source_timestamp.asc()
        )
        .limit(count)
    ).scalars().all()

    if not observations:
        return []

    from datetime import datetime, timezone

    release_time = datetime.now(timezone.utc)

    for observation in observations:
        observation.is_replayed = True
        observation.replayed_at = release_time

    db.commit()

    for observation in observations:
        db.refresh(observation)

    return observations


# ============================================================
# START AUTOMATIC REPLAY
# ============================================================

@router.post("/start")
async def start_replay(
    interval_seconds: int = Query(
        default=5,
        ge=1,
        le=3600,
    ),
):
    if ReplayController.running:
        return {
            "message": "Replay is already running.",
            "running": True,
        }

    ReplayController.task = asyncio.create_task(
        ReplayController.run(
            interval_seconds=interval_seconds
        )
    )

    return {
        "message": "Historical replay started.",
        "running": True,
        "interval_seconds": interval_seconds,
    }


# ============================================================
# STOP AUTOMATIC REPLAY
# ============================================================

@router.post("/stop")
def stop_replay():
    ReplayController.stop()

    return {
        "message": "Historical replay stopped.",
        "running": False,
    }


# ============================================================
# REPLAY STATUS
# ============================================================

@router.get("/status")
def replay_status():
    return ReplayController.status()

@router.get(
    "/current",
    response_model=HistoricalReplayResponse,
)
def get_current_replayed_observation(
    db: Session = Depends(get_db),
):
    observation = db.execute(
        select(HistoricalReplay)
        .where(
            HistoricalReplay.is_replayed == True
        )
        .order_by(
            HistoricalReplay.source_timestamp.desc()
        )
        .limit(1)
    ).scalar_one_or_none()

    if observation is None:
        from fastapi import HTTPException

        raise HTTPException(
            status_code=404,
            detail="No replayed demand observation is available.",
        )

    return observation