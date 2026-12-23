from contextlib import contextmanager
from typing import Iterator

import psycopg
from psycopg.rows import dict_row

from app.config import settings


def get_conn() -> psycopg.Connection:
    """Open a direct psycopg3 connection returning dict rows.

    Uses direct (non-pooled) connections as recommended for Neon free tier.
    """
    if not settings.DATABASE_URL:
        raise RuntimeError("DATABASE_URL is not configured.")
    return psycopg.connect(settings.DATABASE_URL, row_factory=dict_row)


@contextmanager
def db_conn() -> Iterator[psycopg.Connection]:
    """Context manager yielding a psycopg3 connection that commits on success."""
    with get_conn() as conn:
        yield conn
