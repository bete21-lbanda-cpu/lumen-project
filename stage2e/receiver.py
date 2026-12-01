"""LUMEN independent camera receiver. Run one Uvicorn worker per evidence directory."""
import asyncio
import hashlib
import hmac
import io
import json
import os
import re
import sqlite3
import sys
import time
import uuid
from contextlib import asynccontextmanager, closing
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "ocr_experiment/stage2c_sync_test"))
from coordinator import CROP, RecognitionEngine, parse_optional_mw

LIMIT = 512 * 1024


def now():
    return datetime.now(timezone.utc).isoformat()


def connect(root):
    db = sqlite3.connect(root / "acquisitions.sqlite3", timeout=10)
    db.row_factory = sqlite3.Row
    return db


def save(root, device, boot, seq, uptime, received, data):
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format != "JPEG" or image.size != (800, 600):
                raise ValueError()
            image.load()
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(422, "Expected a decodable 800x600 JPEG") from exc
    digest = hashlib.sha256(data).hexdigest()
    with closing(connect(root)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM captures WHERE device=? AND boot=? AND seq=?",
                         (device, boot, seq)).fetchone()
        if old:
            if old["digest"] != digest or old["uptime"] != uptime:
                raise HTTPException(409, "Capture identity already used for different evidence")
            return 200, old["id"]
        ident = uuid.uuid4().hex
        db.execute("INSERT INTO captures VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (ident, device, boot, seq, uptime, received, digest, data, "queued", None))
        return 202, ident


def process_one(root, engine):
    with closing(connect(root)) as db, db:
        row = db.execute("SELECT * FROM captures WHERE status='queued' ORDER BY rowid LIMIT 1").fetchone()
        if row is None:
            return False
        image = root / (row["id"] + ".jpg")
        tmp = image.with_suffix(".jpg.tmp")
        tmp.write_bytes(row["jpeg"])
        tmp.replace(image)
        rec = dict(acquisition_id=row["id"], device_id=row["device"], boot_id=row["boot"],
                   capture_sequence=row["seq"], capture_id=f"{row['device']}/{row['boot']}/{row['seq']}",
                   camera_frame_uptime_ms=row["uptime"], server_received_utc=row["received"],
                   image_filename=image.name, sha256=row["digest"], raw_ocr=None, raw_text=None,
                   confidence=None, demand_mw=None, inference_ms=None, source="simulated_meter_lcd")
        try:
            with Image.open(image) as original:
                raw, text, confidence, elapsed = engine.recognize(original.crop(CROP))
            value = parse_optional_mw(text)
            rec.update(raw_ocr=raw, raw_text=text, confidence=confidence, inference_ms=elapsed,
                       demand_mw=value, status="accepted" if value is not None else "rejected")
        except Exception as exc:
            rec.update(status="ocr_error", error=str(exc))
        completed = datetime.now(timezone.utc)
        rec.update(completed_utc=completed.isoformat(), server_elapsed_ms=1000 * (
            completed - datetime.fromisoformat(row["received"])).total_seconds())
        payload = json.dumps(rec, indent=2, allow_nan=False)
        tmp = image.with_suffix(".json.tmp")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(image.with_suffix(".json"))
        db.execute("UPDATE captures SET status=?, result=? WHERE id=?",
                   (rec["status"], payload, row["id"]))
        return True


def create_app(root, device, key, factory=RecognitionEngine):
    if not key or not device:
        raise ValueError("Configure LUMEN_CAMERA_KEY and LUMEN_CAMERA_ID")
    root = Path(root)
    wake = asyncio.Event()

    @asynccontextmanager
    async def lifespan(app):
        root.mkdir(parents=True, exist_ok=True)
        # A single writer of OCR results owns this directory, including across processes.
        import msvcrt
        with (root / "worker.lock").open("a+b") as lock:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            with closing(connect(root)) as db:
                db.execute("PRAGMA journal_mode=WAL")
                db.execute("""CREATE TABLE IF NOT EXISTS captures (
                    id TEXT PRIMARY KEY, device TEXT, boot TEXT, seq INTEGER, uptime INTEGER,
                    received TEXT, digest TEXT, jpeg BLOB, status TEXT, result TEXT,
                    UNIQUE(device,boot,seq))""")
                db.execute("CREATE INDEX IF NOT EXISTS pending ON captures(status)")
            engine = factory()
            stopping = False

            async def worker():
                while not stopping:
                    wake.clear()
                    if not await asyncio.to_thread(process_one, root, engine):
                        await wake.wait()

            task = asyncio.create_task(worker())
            app.state.worker = task
            try:
                yield
            finally:
                stopping = True
                wake.set()
                await task

    app = FastAPI(title="LUMEN Independent Monitoring", lifespan=lifespan)

    @app.post("/api/acquisition/image")
    async def upload(request: Request):
        received = now()
        h = request.headers
        if not hmac.compare_digest(h.get("x-device-key", "").encode(), key.encode()) or h.get("x-device-id") != device:
            raise HTTPException(401, "Camera authentication failed")
        if request.app.state.worker.done():
            raise HTTPException(503, "OCR worker unavailable")
        if h.get("content-type") != "image/jpeg":
            raise HTTPException(415, "Expected image/jpeg")
        boot = h.get("x-boot-id", "")
        if not re.fullmatch(r"[0-9a-f]{32}", boot):
            raise HTTPException(422, "Invalid boot ID")
        def number(name, low, high):
            value = h.get(name, "")
            if not re.fullmatch(r"[0-9]{1,18}", value) or not low <= int(value) <= high:
                raise HTTPException(422, name)
            return int(value)
        seq = number("x-capture-seq", 1, 2**32 - 1)
        uptime = number("x-uptime-ms", 0, 10**18 - 1)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > LIMIT:
                raise HTTPException(413, "JPEG too large")
            data.extend(chunk)
        code, ident = await asyncio.to_thread(save, root, device, boot, seq, uptime, received, bytes(data))
        wake.set()
        return JSONResponse({"acquisition_id": ident, "receipt": "stored"}, status_code=code)
    return app


def configured_app():
    return create_app(Path(os.getenv("LUMEN_PUSH_EVIDENCE", "stage2e/evidence")),
                      os.getenv("LUMEN_CAMERA_ID"), os.getenv("LUMEN_CAMERA_KEY"))
