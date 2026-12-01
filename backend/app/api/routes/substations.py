from collections import defaultdict

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.models.reference.substation import Substation
from app.models.reference.feeder import Feeder
from app.models.operational.demand_reading import DemandReading


router = APIRouter(
    prefix="/substations",
    tags=["Substations"],
)


@router.get("/summary")
def get_substation_summary(
    db: Session = Depends(get_db)
):
    """
    Return the current substation count and status summary
    directly from the PostgreSQL substation table.
    """

    substations = db.execute(
        select(Substation)
        .order_by(Substation.name)
    ).scalars().all()

    total = len(substations)

    active = sum(
        1
        for substation in substations
        if str(substation.status).lower() == "active"
    )

    inactive = total - active

    return {
        "total": total,
        "active": active,
        "inactive": inactive,
    }


@router.get("/")
def get_substations(
    metadata_only: bool = Query(default=False),
    db: Session = Depends(get_db)
):
    """
    Return all substations stored in PostgreSQL.

    For each substation:
    - basic reference information comes from substation
    - feeder count comes from feeder
    - current demand is calculated from the latest
      available reading for each feeder
    - monitoring source is derived from the latest
      available feeder readings
    """

    # ---------------------------------------------------------
    # 1. GET ALL SUBSTATIONS
    # ---------------------------------------------------------

    substations = db.execute(
        select(Substation)
        .order_by(Substation.name)
    ).scalars().all()

    if not substations:
        return []


    substation_ids = [
        substation.substation_id
        for substation in substations
    ]


    # ---------------------------------------------------------
    # 2. GET ALL FEEDERS FOR THESE SUBSTATIONS
    # ---------------------------------------------------------

    feeders = db.execute(
        select(Feeder)
        .where(
            Feeder.substation_id.in_(
                substation_ids
            )
        )
        .order_by(Feeder.feeder_name)
    ).scalars().all()


    feeders_by_substation = defaultdict(list)

    feeder_ids = []

    for feeder in feeders:

        feeders_by_substation[
            feeder.substation_id
        ].append(feeder)

        feeder_ids.append(
            feeder.feeder_id
        )

    if metadata_only:
        return [{"substation_id": station.substation_id, "name": station.name,
                 "region": station.region, "status": station.status,
                 "feederCount": len(feeders_by_substation[station.substation_id]),
                 "demand": None, "source": "unverified",
                 "latestTimestamp": None} for station in substations]


    # ---------------------------------------------------------
    # 3. GET THE LATEST READING FOR EACH FEEDER
    #
    # row_number() partitions readings by feeder and
    # selects the newest reading for each feeder.
    # ---------------------------------------------------------

    latest_reading_subquery = (
        select(
            DemandReading.reading_id,
            DemandReading.feeder_id,
            DemandReading.timestamp,
            DemandReading.demand_mw,
            DemandReading.source,

            func.row_number()
            .over(
                partition_by=DemandReading.feeder_id,
                order_by=DemandReading.timestamp.desc()
            )
            .label("row_number")
        )
        .where(
            DemandReading.feeder_id.in_(
                feeder_ids
            )
        )
        .subquery()
    )

    latest_readings = db.execute(
        select(latest_reading_subquery)
        .where(
            latest_reading_subquery.c.row_number == 1
        )
    ).all()


    # ---------------------------------------------------------
    # 4. ORGANISE LATEST READINGS BY FEEDER
    # ---------------------------------------------------------

    latest_by_feeder = {}

    for reading in latest_readings:

        latest_by_feeder[
            reading.feeder_id
        ] = reading


    # ---------------------------------------------------------
    # 5. BUILD RESPONSE
    # ---------------------------------------------------------

    response = []


    for substation in substations:

        substation_feeders = (
            feeders_by_substation.get(
                substation.substation_id,
                []
            )
        )


        current_demand = 0.0

        latest_timestamp = None

        sources = set()


        for feeder in substation_feeders:

            reading = latest_by_feeder.get(
                feeder.feeder_id
            )

            if reading is None:
                continue


            # Add latest feeder demand to the
            # substation's current demand.
            current_demand += float(
                reading.demand_mw or 0
            )


            # Track newest timestamp.
            if (
                latest_timestamp is None
                or reading.timestamp >
                latest_timestamp
            ):

                latest_timestamp = (
                    reading.timestamp
                )


            # Track monitoring source.
            if reading.source:

                sources.add(
                    str(reading.source)
                )


        # -----------------------------------------------------
        # SOURCE LABEL
        # -----------------------------------------------------

        if not sources:

            source = "—"

        elif len(sources) == 1:

            source = next(
                iter(sources)
            )

        else:

            source = "SCADA / OCR"


        response.append({

            "substation_id":
                substation.substation_id,

            "name":
                substation.name,

            "region":
                substation.region,

            "status":
                substation.status,

            "feederCount":
                len(substation_feeders),

            "demand":
                round(
                    current_demand,
                    3
                ),

            "source":
                source,

            "latestTimestamp":
                latest_timestamp,

        })


    return response
