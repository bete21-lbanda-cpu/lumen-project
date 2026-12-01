"""Bound the Stage 2H receiver and reconcile new JPEGs with production rows."""
import argparse
import asyncio
from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
import sqlite3
import time

from stage2f_live import BACKEND, CAMERA, EVIDENCE, literal, configured_app
from dotenv import dotenv_values
from sqlalchemy import create_engine, text
import uvicorn


async def main(target):
    engine = create_engine(dotenv_values(BACKEND / ".env")["DATABASE_URL"],
                           connect_args={"options": "-c default_transaction_read_only=on"})
    with engine.connect() as db, closing(sqlite3.connect(EVIDENCE / "acquisitions.sqlite3")) as spool:
        assert db.execute(text("select current_database()")).scalar_one() == "Load-Forecast-V2"
        baseline = {str(r[0]) for r in db.execute(text("select acquisition_id from image_acquisition"))}
        existing = spool.execute("select coalesce(max(rowid),0) from captures").fetchone()[0]
    settings = (CAMERA / "camera_config.h").read_text()
    os.environ.update(LUMEN_PUSH_EVIDENCE=str(EVIDENCE),
                      LUMEN_CAMERA_ID=literal(settings, "CAMERA_ID")[1:-1],
                      LUMEN_CAMERA_KEY=literal(settings, "CAMERA_KEY")[1:-1])
    server = uvicorn.Server(uvicorn.Config(configured_app(), host="0.0.0.0", port=8002,
                                          limit_concurrency=12))
    running = asyncio.create_task(server.serve())
    seen = {}

    def check():
        with engine.connect() as db:
            rows = db.execute(text("select * from image_acquisition order by server_received_utc")).mappings()
            found = {str(r["acquisition_id"]): dict(r) for r in rows if str(r["acquisition_id"]) not in baseline}
        for key in found:
            seen.setdefault(key, datetime.now(timezone.utc))
        return found

    def receipts():
        with closing(sqlite3.connect(EVIDENCE / "acquisitions.sqlite3")) as spool:
            return spool.execute("select id, result from captures where rowid > ? order by rowid",
                                 (existing,)).fetchall()

    try:
        deadline = time.monotonic() + 105
        while not running.done() and time.monotonic() < deadline:
            check()
            new = receipts()
            if len(new) >= target and len(seen) >= len(new):
                break
            await asyncio.sleep(0.20)
    finally:
        server.should_exit = True
        await running
    stopped = datetime.now(timezone.utc)
    for _ in range(40):
        rows = check()
        if len(rows) == len(receipts()):
            break
        await asyncio.sleep(.25)
    results = []
    for key, payload in receipts():
        capture = json.loads(payload) if payload else {"acquisition_id": key, "status": "queued"}
        acquired = next((r for ident, r in rows.items() if ident.replace("-", "") == key), None)
        if acquired:
            observed = seen[str(acquired["acquisition_id"])]
            capture["db_observed_utc"] = observed.isoformat()
            capture["receipt_to_db_observed_ms"] = round((observed - acquired["server_received_utc"]).total_seconds()*1000, 1)
            jpeg = EVIDENCE / acquired["image_reference"]
            capture["jpg_hash_matches"] = jpeg.is_file() and hashlib.sha256(jpeg.read_bytes()).hexdigest() == acquired["sha256"]
        results.append(capture)
    report = {"baseline": len(baseline), "new_db": len(rows), "receiver_stopped_utc": stopped.isoformat(),
              "captures": results}
    path = EVIDENCE / ("stage2h-" + stopped.strftime("%Y%m%dT%H%M%SZ") + ".json")
    with path.open("x", encoding="utf-8") as handle:
        json.dump(report, handle, indent=2)
    print("Report", path, "new receipts", len(results), "new database rows", len(rows))


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--count", type=int, choices=range(1, 16), default=12, metavar="1–15")
    asyncio.run(main(args.parse_args().count))
