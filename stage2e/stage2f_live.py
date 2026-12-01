"""Run a bounded production capture after the Stage 2F migration is verified."""
import asyncio
from hashlib import sha256
import json
import os
from pathlib import Path
import sqlite3
import subprocess

from run import load_web_packages

load_web_packages()
import httpx
import uvicorn
from dotenv import dotenv_values
from sqlalchemy import create_engine, make_url, text

from provision import CAMERA, literal
from receiver import configured_app

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT.parent / "Load_Forecast_FYP_v2.0/backend"
EVIDENCE = ROOT / "stage2e/evidence-stage2f"
OLD_EVIDENCE = ROOT / "stage2e/evidence"
BASE = "http://127.0.0.1:8001"
API = "/api/image-acquisitions"


def start(command, env, log):
    with (EVIDENCE / log).open("xb") as stream:
        process = subprocess.Popen(command, cwd=BACKEND, env=env, stdout=stream,
                                   stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
    print(f"Started {log} process {process.pid}", flush=True)
    return process


async def wait_http(client, url, server, child=None):
    for _ in range(40):
        if server.done() or (child is not None and child.poll() is not None):
            raise RuntimeError(f"Process exited while waiting for {url}")
        try:
            response = await client.get(url)
            if response.status_code == 200:
                return response
        except httpx.TransportError:
            pass
        await asyncio.sleep(0.5)
    raise TimeoutError(f"No response from {url}")


def verify_database():
    url = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"])
    if url.database != "Load-Forecast-V2":
        raise RuntimeError("Wrong database")
    engine = create_engine(url, connect_args={"options": "-c default_transaction_read_only=on"})
    with engine.connect() as conn:
        revision = conn.execute(text("SELECT version_num FROM public.alembic_version")).scalar_one()
        count = conn.execute(text("SELECT count(*) FROM public.image_acquisition")).scalar_one()
    engine.dispose()
    if revision != "20261123_stage2f" or count != 0:
        raise RuntimeError("Expected migrated production database with empty acquisition table")


async def main():
    verify_database()
    if EVIDENCE.exists():
        raise RuntimeError("This test requires a fresh evidence-stage2f directory")
    camera = (CAMERA / "camera_config.h").read_text(encoding="utf-8")
    for variable, macro in (("LUMEN_CAMERA_ID", "CAMERA_ID"), ("LUMEN_CAMERA_KEY", "CAMERA_KEY")):
        os.environ[variable] = literal(camera, macro)[1:-1]
    os.environ["LUMEN_PUSH_EVIDENCE"] = str(EVIDENCE)
    server = uvicorn.Server(uvicorn.Config(configured_app(), host="0.0.0.0", port=8002,
                                         workers=1, limit_concurrency=12))
    receiver = asyncio.create_task(server.serve())
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            receiver_url = literal(camera, "UPLOAD_URL")[1:-1].removesuffix("/api/acquisition/image")
            await wait_http(client, receiver_url + "/openapi.json", receiver)
            print(f"Receiver ready on {receiver_url}", flush=True)
            env = os.environ.copy()
            for key in ("DATABASE_URL", "LUMEN_CAMERA_KEY"):
                env.pop(key, None)
            db_python = str(BACKEND / ".venv-stage2b/Scripts/python.exe")
            sync = start([db_python, "-B", "-m", "dotenv", "--file", ".env", "run", "--", db_python,
                          "-B", "-u", "-m", "scripts.stage2f_sync", "--evidence", str(EVIDENCE), "--follow"],
                         env, "sync.log")
            env["PYTHONPATH"] = str(BACKEND / ".venv-ml/Lib/site-packages")
            env["LUMEN_DEMO_MODE"] = "true"
            python = str(Path.home() / "AppData/Local/Programs/Python/Python313/python.exe")
            backend = start([python, "-B", "-m", "uvicorn", "app.main:app", "--env-file", ".env",
                             "--host", "127.0.0.1", "--port", "8001"], env, "backend.log")
            await wait_http(client, BASE + "/openapi.json", receiver, backend)
            if (await client.get(BASE + API + "/latest")).status_code != 401:
                raise RuntimeError("Unauthenticated request was not refused")
            auth = await client.post(BASE + "/auth/demo-session")
            auth.raise_for_status()
            client.headers["Authorization"] = "Bearer " + auth.json()["access_token"]
            for _ in range(40):
                if sync.poll() is not None:
                    raise RuntimeError("Sync process exited. See sync.log.")
                res = await client.get(BASE + API + "/statistics")
                res.raise_for_status()
                if res.json()["total"] >= 5:
                    break
                await asyncio.sleep(1)
            else:
                raise TimeoutError("Fewer than five live camera records reached PostgreSQL")
            server.should_exit = True
            await receiver
            # Let sync catch up to the last OCR result completed during shutdown.
            with sqlite3.connect(EVIDENCE / "acquisitions.sqlite3") as spool:
                completed = spool.execute("SELECT count(*) FROM captures WHERE result IS NOT NULL").fetchone()[0]
                received = spool.execute("SELECT count(*) FROM captures").fetchone()[0]
            for _ in range(10):
                stats = (await client.get(BASE + API + "/statistics")).json()
                if stats["total"] == completed:
                    break
                await asyncio.sleep(1)
            else:
                raise RuntimeError("Sync did not catch up to completed OCR")
            history = (await client.get(BASE + API + "/history?limit=50")).json()["items"]
            latest = (await client.get(BASE + API + "/latest?substation_id=11")).json()["measurement"]
            old = {p.stem for p in OLD_EVIDENCE.glob("*.jpg")}
            results = []
            for record in reversed(history):
                ident = record["acquisition_id"]
                stem = ident.replace("-", "")
                detail = await client.get(BASE + API + "/" + ident)
                detail.raise_for_status()
                jpeg = EVIDENCE / (stem + ".jpg")
                if (stem in old or not jpeg.is_file() or sha256(jpeg.read_bytes()).hexdigest() != record["sha256"]
                        or detail.json()["evidence"]["sha256"] != record["sha256"]):
                    raise RuntimeError("Evidence identity or hash mismatch")
                results.append({k: record[k] for k in ("acquisition_id", "capture_sequence",
                    "camera_frame_uptime_ms", "server_received_utc", "validation_status", "raw_ocr_text",
                    "demand_mw", "inference_ms", "processing_ms")})
            if not latest or latest["substation_id"] != 11 or len(results) != stats["total"]:
                raise RuntimeError("Expected an accepted City South reading and complete API history")
            report = {"receipt_count": received, "stats": stats, "latest": latest["demand_mw"],
                      "receiver_stopped": True, "backend_url": BASE, "captures": results}
            (EVIDENCE / "live-report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
            print(json.dumps(report, indent=2))
    finally:
        server.should_exit = True
        await receiver


if __name__ == "__main__":
    asyncio.run(main())
