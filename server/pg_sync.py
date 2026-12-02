"""
Supabase / PostgreSQL snapshot persistence for SQLite (operations.db).

When DATABASE_URL (or SUPABASE_DB_URL) is configured in environment variables:
- On server startup, restores the latest gzip-compressed SQLite backup from Postgres
  to data/operations.db if one exists, preventing ephemeral container resets on Render.
- After any mutating API request, performs an online SQLite backup (.backup API)
  and uploads the compressed snapshot to Postgres in a background thread.
"""

from __future__ import annotations

import gzip
import logging
import os
import sqlite3
import tempfile
import threading
from datetime import datetime
from typing import Any

logger = logging.getLogger(__name__)

_SYNC_LOCK = threading.Lock()
_DEBOUNCE_LOCK = threading.Lock()
_DEBOUNCE_TIMER: threading.Timer | None = None
_LAST_SYNC_AT: str | None = None
_LAST_SYNC_ERROR: str | None = None
_LAST_RESTORE_AT: str | None = None


def get_database_url() -> str:
    url = (os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL") or "").strip()
    if not url:
        for k, v in os.environ.items():
            if k.strip().upper() in ("DATABASE_URL", "SUPABASE_DB_URL") and (v or "").strip():
                url = v.strip()
                break
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://") :]
    return url


def is_configured() -> bool:
    return bool(get_database_url())


def _connect_pg():
    import psycopg2

    url = get_database_url()
    if not url:
        raise RuntimeError("DATABASE_URL is not configured")
    if "sslmode=" not in url:
        sep = "&" if "?" in url else "?"
        url = f"{url}{sep}sslmode=require"
    return psycopg2.connect(url, connect_timeout=10)


def _ensure_table(pg_conn) -> None:
    with pg_conn.cursor() as cur:
        cur.execute(
            """
            CREATE TABLE IF NOT EXISTS app_db_snapshots (
                id INTEGER PRIMARY KEY,
                updated_at TEXT NOT NULL,
                size_bytes INTEGER NOT NULL,
                payload BYTEA NOT NULL
            )
            """
        )
    pg_conn.commit()


def restore_from_postgres(db_path: str) -> dict[str, Any]:
    """Downloads the latest SQLite snapshot from Postgres (if any) into db_path."""
    global _LAST_RESTORE_AT, _LAST_SYNC_ERROR
    if not is_configured():
        return {"status": "disabled", "restored": False}

    try:
        with _connect_pg() as pg_conn:
            _ensure_table(pg_conn)
            with pg_conn.cursor() as cur:
                cur.execute(
                    "SELECT updated_at, size_bytes, payload FROM app_db_snapshots WHERE id = 1"
                )
                row = cur.fetchone()
        if not row:
            return {"status": "empty", "restored": False}

        updated_at, size_bytes, payload = row
        raw_bytes = gzip.decompress(bytes(payload))

        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        tmp_path = f"{db_path}.restore.tmp"
        with open(tmp_path, "wb") as f:
            f.write(raw_bytes)

        # Remove stale WAL/SHM sidecars before replacing the SQLite file
        for suffix in ("-wal", "-shm"):
            sidecar = f"{db_path}{suffix}"
            if os.path.exists(sidecar):
                try:
                    os.remove(sidecar)
                except OSError:
                    pass

        os.replace(tmp_path, db_path)
        _LAST_RESTORE_AT = datetime.now().isoformat()
        _LAST_SYNC_ERROR = None
        logger.info("Restored SQLite DB from Supabase Postgres (%s, %d bytes)", updated_at, len(raw_bytes))
        return {
            "status": "restored",
            "restored": True,
            "snapshotUpdatedAt": updated_at,
            "sizeBytes": len(raw_bytes),
        }
    except Exception as e:
        _LAST_SYNC_ERROR = str(e)
        logger.warning("Failed to restore DB from Postgres: %s", e)
        return {"status": "error", "restored": False, "error": str(e)}


def sync_to_postgres(db_path: str) -> dict[str, Any]:
    """Creates an online SQLite backup and uploads the compressed snapshot to Postgres."""
    global _LAST_SYNC_AT, _LAST_SYNC_ERROR
    if not is_configured():
        return {"status": "disabled", "synced": False}
    if not os.path.exists(db_path):
        return {"status": "missing_db", "synced": False}

    with _SYNC_LOCK:
        tmp_fd, tmp_backup = tempfile.mkstemp(suffix=".db")
        os.close(tmp_fd)
        try:
            src = sqlite3.connect(db_path, timeout=10.0)
            dst = sqlite3.connect(tmp_backup)
            try:
                src.backup(dst)
            finally:
                dst.close()
                src.close()

            with open(tmp_backup, "rb") as f:
                raw_bytes = f.read()
            compressed = gzip.compress(raw_bytes, compresslevel=6)
            now_iso = datetime.now().isoformat()

            with _connect_pg() as pg_conn:
                _ensure_table(pg_conn)
                with pg_conn.cursor() as cur:
                    cur.execute(
                        """
                        INSERT INTO app_db_snapshots (id, updated_at, size_bytes, payload)
                        VALUES (1, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            updated_at = EXCLUDED.updated_at,
                            size_bytes = EXCLUDED.size_bytes,
                            payload = EXCLUDED.payload
                        """,
                        (now_iso, len(raw_bytes), compressed),
                    )
                pg_conn.commit()

            _LAST_SYNC_AT = now_iso
            _LAST_SYNC_ERROR = None
            return {
                "status": "synced",
                "synced": True,
                "updatedAt": now_iso,
                "rawBytes": len(raw_bytes),
                "compressedBytes": len(compressed),
            }
        except Exception as e:
            _LAST_SYNC_ERROR = str(e)
            logger.warning("Failed to sync DB to Postgres: %s", e)
            return {"status": "error", "synced": False, "error": str(e)}
        finally:
            if os.path.exists(tmp_backup):
                try:
                    os.remove(tmp_backup)
                except OSError:
                    pass


def schedule_sync(db_path: str, delay_seconds: float = 1.5) -> None:
    """Debounces background syncs to Postgres after mutating API calls."""
    global _DEBOUNCE_TIMER
    if not is_configured():
        return

    with _DEBOUNCE_LOCK:
        if _DEBOUNCE_TIMER is not None:
            _DEBOUNCE_TIMER.cancel()
        timer = threading.Timer(delay_seconds, sync_to_postgres, args=(db_path,))
        timer.daemon = True
        timer.start()
        _DEBOUNCE_TIMER = timer


def get_status() -> dict[str, Any]:
    return {
        "configured": is_configured(),
        "envKeysMatched": [k for k in os.environ if "DATABASE" in k.upper() or "SUPABASE" in k.upper()],
        "lastSyncAt": _LAST_SYNC_AT,
        "lastRestoreAt": _LAST_RESTORE_AT,
        "lastError": _LAST_SYNC_ERROR,
    }
