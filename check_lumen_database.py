"""Read-only PostgreSQL preflight using the backend's own database settings."""
import sys

from sqlalchemy import text
try:
    from app.database.session import engine

    with engine.connect() as connection:
        name, version, table = connection.execute(text(
            "SELECT current_database(), current_setting('server_version_num'), "
            "to_regclass('image_acquisition') IS NOT NULL"
        )).one()
    if name != "Load-Forecast-V2" or int(version) // 10000 != 19 or not table:
        sys.exit("Unexpected database, server major version, or missing image acquisition schema.")
except Exception:
    sys.exit("Database connection or schema check failed. Verify the backend .env and PostgreSQL service.")
print("PostgreSQL 19 / Load-Forecast-V2 / image_acquisition ready")
