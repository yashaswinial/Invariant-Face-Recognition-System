
import os
import threading
from pathlib import Path

from dotenv import load_dotenv
from psycopg_pool import ConnectionPool

load_dotenv(Path(__file__).resolve().parent / ".env")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "5432")),
    "dbname": os.getenv("DB_NAME", "invariant_face_db"),
    "user": os.getenv("DB_USER", "postgres"),
    "password": os.getenv("DB_PASSWORD"),
    "connect_timeout": 5,
}

_pool = None
_pool_lock = threading.Lock()


def get_connection():
    global _pool

    if not DB_CONFIG["password"]:
        raise RuntimeError(
            "DB_PASSWORD is missing from the backend .env file."
        )

    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = ConnectionPool(
                    kwargs=DB_CONFIG,
                    min_size=1,
                    max_size=10,
                    timeout=10,
                    open=True,
                )

    return _pool.connection()


def close_connection_pool():
    global _pool

    if _pool is not None:
        _pool.close()
        _pool = None
