"""Create a disposable PostgreSQL database and test Stage 2F with saved evidence."""
import asyncio
from contextlib import closing
from datetime import timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
from uuid import UUID, uuid4

import httpx
from alembic import command
from alembic.config import Config
from dotenv import dotenv_values
from sqlalchemy import create_engine, make_url, text
from sqlalchemy.exc import OperationalError

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT.parent / "Load_Forecast_FYP_v2.0/backend"
BIN = Path("C:/Program Files/PostgreSQL/19/bin")
sys.path.insert(0, str(BACKEND))


def counts(conn, tables):
    return {name: conn.execute(text(f'SELECT count(*) FROM "{name}"')).scalar_one() for name in tables}


def main():
    source = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"])
    assert source.database == "Load-Forecast-V2"
    read = create_engine(source, connect_args={"options": "-c default_transaction_read_only=on"})
    with read.connect() as conn:
        revision = conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
        assert revision == "20261120_stage1"
        station = conn.execute(text("SELECT * FROM substation WHERE name='City South 132_11kV'")).mappings().one()
        tables = conn.execute(text("SELECT tablename FROM pg_tables WHERE schemaname='public'")).scalars().all()
        baseline = counts(conn, tables)
    name = "lumen_stage2f_test_" + uuid4().hex[:10]
    admin = create_engine(source.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(text("CREATE DATABASE " + name))
    admin.dispose()
    print("Disposable PostgreSQL database:", name, flush=True)
    target = source.set(database=name)
    env = os.environ | dict(PGHOST=source.host, PGPORT=str(source.port or 5432),
                            PGUSER=source.username, PGPASSWORD=source.password,
                            PGCONNECT_TIMEOUT="5", PSQL_PAGER="")
    with tempfile.TemporaryDirectory() as temp:
        dump = Path(temp) / "schema.sql"
        subprocess.run([str(BIN / "pg_dump.exe"), "--schema-only", "--schema=public",
                        "--no-owner", "--no-privileges", "-w", "-f", str(dump), source.database],
                       env=env, check=True)
        # PostgreSQL creates public before the schema-only copy is restored.
        schema = dump.read_bytes().replace(b"CREATE SCHEMA public;", b"CREATE SCHEMA IF NOT EXISTS public;")
        dump.write_bytes(schema)
        subprocess.run([str(BIN / "psql.exe"), "-X", "-w", "-q", "-v", "ON_ERROR_STOP=1",
                        "-f", str(dump), name], env=env, check=True, stdout=subprocess.DEVNULL)
    engine = create_engine(target)
    from app.models.reference.substation import Substation
    with engine.begin() as conn:
        conn.execute(Substation.__table__.insert().values(dict(station)))
        conn.execute(text("INSERT INTO alembic_version VALUES (:revision)"), {"revision": revision})
        before = counts(conn, set(tables) - {"alembic_version"})
    os.environ["DATABASE_URL"] = target.render_as_string(hide_password=False)
    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("prepend_sys_path", str(BACKEND))
    command.upgrade(config, "20261123_stage2f")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "20261123_stage2f"
        assert counts(conn, before) == before
    evidence = ROOT / "stage2e/evidence"
    jpeg_hashes = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in evidence.glob("*.jpg")}
    from app.services.image_acquisition_sync import sync_completed, store_result
    from app.models.image_acquisition import image_acquisition
    from sqlalchemy import select
    device = "city-south-cam"
    failed = create_engine(target.set(host="127.0.0.1", port=1), connect_args={"connect_timeout": 2})
    try:
        sync_completed(failed, evidence, device)
    except OperationalError:
        pass
    else:
        raise AssertionError("Expected PostgreSQL outage")
    finally:
        failed.dispose()
    cursor = sync_completed(engine, evidence, device)
    assert sync_completed(engine, evidence, device) == cursor
    with engine.connect() as conn:
        rows = conn.execute(select(image_acquisition).order_by(image_acquisition.c.capture_sequence)).mappings().all()
    assert [float(row["demand_mw"]) for row in rows] == [64.84, 64.84, 64.76, 64.76, 64.80, 64.80]
    original = dict(rows[0])
    assert original["substation_id"] == 11
    assert original["server_received_utc"].astimezone(timezone.utc).isoformat() == (
        json.loads((evidence / Path(original["image_reference"]).with_suffix(".json")).read_text())["server_received_utc"]
    )
    try:
        store_result(engine, original | {"acquisition_id": uuid4()})
    except ValueError:
        pass
    else:
        raise AssertionError("Conflicting capture identity was accepted")
    # Copy one receipt to a new synthetic spool with a terminal OCR rejection.
    with tempfile.TemporaryDirectory() as temp:
        fake = Path(temp)
        ident = uuid4()
        jpeg = (evidence / original["image_reference"]).read_bytes()
        synthetic = json.loads((evidence / Path(original["image_reference"]).with_suffix(".json")).read_text())
        synthetic.update(acquisition_id=ident.hex, boot_id="a" * 32, status="rejected", demand_mw=None,
                         image_filename=ident.hex + ".jpg", raw_text="unreadable")
        (fake / synthetic["image_filename"]).write_bytes(jpeg)
        with closing(sqlite3.connect(fake / "acquisitions.sqlite3")) as db, db:
            db.execute("CREATE TABLE captures(id, device, boot, seq, uptime, received, digest, status, result)")
            db.execute("INSERT INTO captures VALUES (?,?,?,?,?,?,?,?,?)",
                       (*[synthetic[key] for key in ("acquisition_id", "device_id", "boot_id", "capture_sequence",
                                                   "camera_frame_uptime_ms", "server_received_utc", "sha256", "status")],
                        json.dumps(synthetic)))
        assert sync_completed(engine, fake, device) == 1
    asyncio.run(api_check(ident))
    assert jpeg_hashes == {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in evidence.glob("*.jpg")}
    with engine.connect() as conn:
        assert counts(conn, before) == before
    with read.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == revision
        assert counts(conn, tables) == baseline
    print("PASS: migration, six JPEG-backed records, retry, collision, outage recovery, rejection, APIs and both legacy table baselines")


async def api_check(rejected_id: UUID):
    from fastapi import FastAPI, Header, HTTPException
    from app.api.routes.image_acquisitions import build_router
    from app.api.routes.system_forecast import router as forecast_router

    def authorize(authorization: str | None = Header(None)):
        if authorization != "Bearer synthetic-test":
            raise HTTPException(401)

    app = FastAPI()
    app.include_router(build_router(authorize))
    app.include_router(forecast_router)
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        path = "/api/image-acquisitions"
        assert (await client.get(path + "/history")).status_code == 401
        client.headers["Authorization"] = "Bearer synthetic-test"
        assert (await client.get(path + "/statistics?substation_id=11")).json() == {
            "total": 7, "accepted": 6, "rejected": 1, "ocr_error": 0,
        }
        latest = (await client.get(path + "/latest")).json()["measurement"]
        assert latest["capture_sequence"] == 273 and latest["demand_mw"] == 64.8 and latest["unit"] == "MW"
        assert (await client.get(path + "/latest?substation_id=0")).json() == {"measurement": None}
        assert len((await client.get(path + "/history?limit=2&offset=1")).json()["items"]) == 2
        rejected = (await client.get(path + "/" + str(rejected_id))).json()
        assert rejected["demand_mw"] is None and rejected["validation_status"] == "rejected"
        assert rejected["meter_context"] == "simulated_meter_lcd"
        assert rejected["evidence"]["sha256"] == rejected["sha256"]
        assert "image_reference" not in rejected and "error_detail" not in rejected
        assert (await client.get(path + "/" + str(uuid4()))).status_code == 404
        assert (await client.get("/system-forecasts/")).json() == []


if __name__ == "__main__":
    main()
