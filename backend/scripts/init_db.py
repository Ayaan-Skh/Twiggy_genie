"""Apply backend/sql/schema.sql to DATABASE_URL."""

from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db import db_conn  # noqa: E402

SCHEMA_PATH = BACKEND_DIR / "sql" / "schema.sql"


def init_db() -> None:
    sql = SCHEMA_PATH.read_text(encoding="utf-8")
    with db_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(sql)
    print(f"Applied schema from {SCHEMA_PATH}")


if __name__ == "__main__":
    init_db()
