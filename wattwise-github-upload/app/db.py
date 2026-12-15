"""PostgreSQL connection pooling and query helpers."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg2
from flask import current_app, g
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool

from database.seed import ensure_demo_user

_pool: ThreadedConnectionPool | None = None


def init_pool(app) -> ThreadedConnectionPool:
    """Initialize the threaded PostgreSQL connection pool."""
    global _pool
    if _pool is None:
        _pool = ThreadedConnectionPool(
            minconn=app.config.get("DB_POOL_MIN", 1),
            maxconn=app.config.get("DB_POOL_MAX", 10),
            dsn=app.config["DATABASE_URL"],
        )
    return _pool


def close_pool() -> None:
    """Close all pooled connections cleanly."""
    global _pool
    if _pool is not None:
        _pool.closeall()
        _pool = None


def get_db():
    """Get a per-request PostgreSQL connection from the pool."""
    if "db_conn" not in g:
        pool = init_pool(current_app)
        conn = pool.getconn()
        # Verify connection is alive in case DB restarted
        try:
            with conn.cursor() as cur:
                cur.execute("SELECT 1")
        except psycopg2.Error:
            pool.putconn(conn, close=True)
            conn = pool.getconn()
        g.db_conn = conn
    return g.db_conn


def teardown_db(_exception=None) -> None:
    """Return the request connection back to the pool."""
    conn = g.pop("db_conn", None)
    if conn is not None and _pool is not None:
        if _exception is not None:
            conn.rollback()
        _pool.putconn(conn)


@contextmanager
def db_cursor(commit: bool = False):
    """Yield a RealDictCursor and optionally commit on exit."""
    conn = get_db()
    with conn.cursor(cursor_factory=RealDictCursor) as cur:
        try:
            yield cur
            if commit:
                conn.commit()
        except Exception:
            conn.rollback()
            raise


def fetch_one(query: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with db_cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return dict(row) if row is not None else None


def fetch_all(query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with db_cursor() as cur:
        cur.execute(query, params)
        return [dict(r) for r in cur.fetchall()]


def execute_query(query: str, params: tuple[Any, ...] = (), commit: bool = True) -> int:
    with db_cursor(commit=commit) as cur:
        cur.execute(query, params)
        return cur.rowcount


def init_db(app) -> None:
    """Apply SQL schema idempotently and seed the demo account."""
    schema_path = Path(__file__).resolve().parent.parent / "database" / "schema.sql"
    schema_sql = schema_path.read_text(encoding="utf-8")

    pool = init_pool(app)
    conn = pool.getconn()
    try:
        with conn.cursor() as cur:
            cur.execute(schema_sql)
        conn.commit()
        ensure_demo_user(conn)
    except Exception:
        conn.rollback()
        raise
    finally:
        pool.putconn(conn)
