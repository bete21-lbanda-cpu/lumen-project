"""Read-only PostgreSQL preflight and backup for the Stage 2F approval gate."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from dotenv import dotenv_values
from psycopg2 import connect, sql
from sqlalchemy import make_url

BACKEND = Path(__file__).resolve().parents[2] / "Load_Forecast_FYP_v2.0/backend"
PG_BIN = Path("C:/Program Files/PostgreSQL/19/bin")
DATABASE = "Load-Forecast-V2"
REVISION = "20261120_stage1"
EXPECTED = {
    "alembic_version", "capture_attempt", "demand_reading", "feeder", "forecast",
    "forecast_input", "historical_replay", "model_replay_observation", "replay_session",
    "replay_station_observation", "substation", "system_forecast", "users",
}


class HashSink:
    def __init__(self):
        self.hash = sha256()

    def write(self, chunk):
        self.hash.update(chunk.encode("utf-8") if isinstance(chunk, str) else chunk)


def run(output):
    url = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"])
    if url.database != DATABASE:
        raise SystemExit("Unexpected database name in the private configuration")
    params = dict(host=url.host, port=url.port or 5432, dbname=url.database,
                  user=url.username, password=url.password, connect_timeout=10)
    env = os.environ | dict(PGHOST=params["host"], PGPORT=str(params["port"]),
                            PGDATABASE=DATABASE, PGUSER=params["user"], PGPASSWORD=params["password"],
                            PGOPTIONS="-c default_transaction_read_only=on", PGCLIENTENCODING="UTF8")
    with connect(**params) as conn:
        conn.set_session(readonly=True, isolation_level="REPEATABLE READ")
        conn.set_client_encoding("UTF8")
        with conn.cursor() as cur:
            cur.execute("SELECT current_database(), current_setting('server_version')")
            database, server_version = cur.fetchone()
            cur.execute("SELECT version_num FROM public.alembic_version")
            if database != DATABASE or cur.fetchall() != [(REVISION,)]:
                raise SystemExit("Production target or Alembic revision did not match the preconditions")
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname='public'")
            if {row[0] for row in cur} != EXPECTED:
                raise SystemExit("Unexpected public table inventory")
            cur.execute("SELECT pg_export_snapshot()")
            (snapshot,) = cur.fetchone()
            cur.execute("SET LOCAL TIME ZONE 'UTC'")
            print(f"Verified {database} on PostgreSQL {server_version}, at {REVISION}", flush=True)
            now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
            folder = output / f"lumen-stage2f-pre_{now}"
            folder.mkdir(parents=True)
            archive = folder / f"{DATABASE}_{now}.backup"
            subprocess.run([str(PG_BIN / "pg_dump.exe"), "-w", "-Fc", "--snapshot", snapshot,
                            "--file", str(archive)], check=True, env=env)
            print(f"Backup finished: {archive}", flush=True)
            baseline = {}
            for name in sorted(EXPECTED):
                table = sql.Identifier("public", name)
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(table))
                (count,) = cur.fetchone()
                digest = HashSink()
                cur.copy_expert(sql.SQL("COPY (SELECT row_to_json(t)::text FROM {} AS t "
                                        'ORDER BY row_to_json(t)::text COLLATE "C") TO STDOUT').format(table).as_string(conn),
                                digest)
                baseline[name] = {"count": count, "sha256": digest.hash.hexdigest()}
    with (folder / "archive-contents.txt").open("wb") as stream:
        subprocess.run([str(PG_BIN / "pg_restore.exe"), "--list", str(archive)],
                       check=True, stdout=stream)
    subprocess.run([str(PG_BIN / "pg_restore.exe"), "--exit-on-error", "--file", os.devnull,
                    str(archive)], check=True)
    digest = sha256()
    with archive.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    manifest = {"database": database, "server_version": server_version, "revision": REVISION,
                "archive": archive.name, "archive_bytes": archive.stat().st_size,
                "archive_sha256": digest.hexdigest(), "readback": "pg_restore --list and full offline decode passed",
                "table_baseline": baseline}
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k,v in manifest.items() if k != "table_baseline"}, indent=2))
    print("Tables:", {name: value["count"] for name, value in baseline.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())
