"""Compare the approved backup snapshot with the live Stage 2F database."""
from hashlib import sha256
import json
from pathlib import Path
import sys

from sqlalchemy import make_url
from dotenv import dotenv_values
from psycopg2 import connect, sql

from stage2f_preflight import BACKEND, DATABASE, EXPECTED, HashSink, REVISION

NEW_REVISION = "20261123_stage2f"
MIGRATION_SHA = "95d71552b07272f9a8947438f7e15e7b814df2df3647edb85f5bf1a17c2d938d"


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def verify(manifest_path, mode):
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    archive = manifest_path.parent / manifest["archive"]
    require(sha256(archive.read_bytes()).hexdigest() == manifest["archive_sha256"],
            "Approved backup hash mismatch")
    require(manifest["database"] == DATABASE and manifest["revision"] == REVISION,
            "Wrong backup baseline")
    migration = BACKEND / "alembic/versions/20261123_stage2f_image_acquisition.py"
    require(sha256(migration.read_bytes()).hexdigest() == MIGRATION_SHA, "Reviewed migration file changed")
    url = make_url(dotenv_values(BACKEND / ".env")["DATABASE_URL"])
    require(url.database == DATABASE, "Wrong database in .env")
    post = mode != "before"
    revision = NEW_REVISION if post else REVISION
    params = dict(host=url.host, port=url.port or 5432, user=url.username,
                  password=url.password, dbname=DATABASE, connect_timeout=10)
    with connect(**params) as conn:
        conn.set_session(readonly=True, isolation_level="REPEATABLE READ")
        conn.set_client_encoding("UTF8")
        with conn.cursor() as cur:
            cur.execute("SET LOCAL TIME ZONE 'UTC'")
            cur.execute("SELECT current_database(), version_num FROM public.alembic_version")
            require(cur.fetchall() == [(DATABASE, revision)], "Database or Alembic revision mismatch")
            cur.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
            require({r[0] for r in cur} == EXPECTED | ({"image_acquisition"} if post else set()),
                    "Unexpected public table inventory")
            counts = {}
            for name in sorted(EXPECTED):
                table = sql.Identifier("public", name)
                cur.execute(sql.SQL("SELECT count(*) FROM {}").format(table))
                counts[name] = cur.fetchone()[0]
                expected = manifest["table_baseline"][name]
                require(counts[name] == expected["count"], f"{name} row count changed")
                if name == "alembic_version" and post:
                    continue  # The expected revision marker was checked above.
                sink = HashSink()
                cur.copy_expert(sql.SQL("COPY (SELECT row_to_json(t)::text FROM {} AS t "
                                        'ORDER BY row_to_json(t)::text COLLATE "C") TO STDOUT')
                                .format(table).as_string(conn), sink)
                require(sink.hash.hexdigest() == expected["sha256"], f"{name} row hash changed")
            if post:
                cur.execute("SELECT count(*) FROM public.image_acquisition")
                counts["image_acquisition"] = cur.fetchone()[0]
                if mode == "after":
                    require(counts["image_acquisition"] == 0, "Unexpected records before receiver startup")
    if post:
        def schema(database):
            with connect(**(params | {"dbname": database})) as check:
                check.set_session(readonly=True)
                with check.cursor() as cur:
                    cur.execute("""SELECT conname, pg_get_constraintdef(oid)
                        FROM pg_constraint WHERE conrelid = 'public.image_acquisition'::regclass
                        ORDER BY conname""")
                    constraints = cur.fetchall()
                    cur.execute("""SELECT indexname, indexdef FROM pg_indexes
                        WHERE schemaname='public' AND tablename='image_acquisition' ORDER BY indexname""")
                    return constraints, cur.fetchall()
        actual = schema(DATABASE)
        require(actual == schema("lumen_stage2f_test_b1e084ec4a"), "Image acquisition schema differs from test")
        print("Constraints:", [name for name, _ in actual[0]])
        print("Indexes:", [name for name, _ in actual[1]])
    print(json.dumps({"database": DATABASE, "revision": revision, "counts": counts,
                      "data_hashes": "12 legacy tables match; revision marker updated" if post
                      else "all 13 match backup"}, indent=2))


if __name__ == "__main__":
    require(len(sys.argv) == 3 and sys.argv[2] in {"before", "after", "live"},
            "Supply manifest and before/after/live")
    verify(Path(sys.argv[1]), sys.argv[2])
