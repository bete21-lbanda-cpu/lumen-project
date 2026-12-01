"""Read-only views of locally captured simulated-meter OCR results."""
from datetime import timezone
from hashlib import sha256
import os
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.orm import Session

from app.database.session import get_db
from app.api.routes.meter_preview import camera_preview
from app.models.image_acquisition import image_acquisition


def build_router(reader):
    router = APIRouter(prefix="/api/image-acquisitions", tags=["Image acquisition"],
                       dependencies=[Depends(reader)])
    table = image_acquisition
    c = table.c
    statuses = ("accepted", "rejected", "ocr_error")

    def execute(db, query):
        try:
            return db.execute(query)
        except OperationalError:
            raise HTTPException(503, "Acquisition database unavailable") from None
        except ProgrammingError as exc:
            if getattr(exc.orig, "pgcode", None) == "42P01":
                raise HTTPException(503, "Stage 2F database migration is pending") from None
            raise

    def public(row):
        data = {key: value for key, value in row.items()
                if key not in {"image_reference", "error_detail"}}
        for key in ("server_received_utc", "completed_utc"):
            data[key] = data[key].astimezone(timezone.utc)
        if data["demand_mw"] is not None:
            data["demand_mw"] = float(data["demand_mw"])
        data["unit"] = "MW"
        data["validation_message"] = {
            "rejected": "OCR output did not pass meter reading validation.",
            "ocr_error": "OCR processing failed. No demand was recorded.",
        }.get(data["validation_status"])
        return data

    @router.get("/latest")
    def latest(substation_id: int | None = None, db: Session = Depends(get_db)):
        query = select(table).where(c.validation_status == "accepted")
        if substation_id is not None:
            query = query.where(c.substation_id == substation_id)
        row = execute(db, query.order_by(c.server_received_utc.desc(), c.acquisition_id).limit(1)).mappings().first()
        return {"measurement": public(row) if row else None}

    @router.get("/history")
    def history(db: Session = Depends(get_db), substation_id: int | None = None,
                limit: int = Query(50, ge=1, le=200), offset: int = Query(0, ge=0)):
        query = select(table)
        if substation_id is not None:
            query = query.where(c.substation_id == substation_id)
        rows = execute(db, query.order_by(c.server_received_utc.desc(), c.acquisition_id)
                       .limit(limit).offset(offset)).mappings()
        return {"items": [public(row) for row in rows], "limit": limit, "offset": offset}

    @router.get("/statistics")
    def statistics(substation_id: int | None = None, db: Session = Depends(get_db)):
        query = select(c.validation_status, func.count()).group_by(c.validation_status)
        if substation_id is not None:
            query = query.where(c.substation_id == substation_id)
        counts = dict(execute(db, query).all())
        return {"total": sum(counts.values()), **{key: counts.get(key, 0) for key in statuses}}

    router.add_api_route("/preview", camera_preview, methods=["GET"],
                         responses={200: {"content": {"multipart/x-mixed-replace": {}}}})

    @router.get("/{acquisition_id}")
    def evidence(acquisition_id: UUID, db: Session = Depends(get_db)):
        row = execute(db, select(table).where(c.acquisition_id == acquisition_id)).mappings().one_or_none()
        if row is None:
            raise HTTPException(404, "Synced acquisition not found")
        data = public(row)
        data["evidence"] = {"media_type": "image/jpeg", "sha256": data["sha256"]}
        return data

    @router.get("/{acquisition_id}/image", response_class=Response,
                responses={200: {"content": {"image/jpeg": {}}}})
    def jpeg(acquisition_id: UUID, db: Session = Depends(get_db)):
        row = execute(db, select(c.image_reference, c.sha256).where(
            c.acquisition_id == acquisition_id)).one_or_none()
        expected = acquisition_id.hex + ".jpg"
        configured = os.getenv("LUMEN_IMAGE_EVIDENCE_DIR")
        if row is None or row.image_reference != expected:
            raise HTTPException(404, "Acquisition image unavailable")
        if not configured or not Path(configured).is_absolute():
            raise HTTPException(503, "Acquisition image storage is not configured")
        try:
            root = Path(configured).resolve(strict=True)
            image = (root / expected).resolve(strict=True)
            if image.parent != root or image.name != expected:
                raise HTTPException(404, "Acquisition image unavailable")
            with image.open("rb") as stream:
                data = stream.read(512 * 1024 + 1)
        except (OSError, RuntimeError):
            raise HTTPException(404, "Acquisition image unavailable") from None
        if (len(data) > 512 * 1024 or not data.startswith(b"\xff\xd8\xff")
                or sha256(data).hexdigest() != row.sha256):
            raise HTTPException(409, "Acquisition image failed integrity verification")
        return Response(data, media_type="image/jpeg", headers={
            "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
        })

    return router
