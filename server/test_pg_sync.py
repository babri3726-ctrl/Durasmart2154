import sqlite3
from server import pg_sync


class _FakePgCursor:
    def __init__(self, store: dict):
        self.store = store
        self._row = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql: str, params=()):
        s = " ".join(sql.split()).upper()
        if s.startswith("SELECT UPDATED_AT"):
            self._row = self.store.get(1)
        elif s.startswith("INSERT INTO APP_DB_SNAPSHOTS"):
            self.store[1] = (params[0], params[1], params[2])

    def fetchone(self):
        return self._row


class _FakePgConn:
    def __init__(self, store: dict):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def cursor(self):
        return _FakePgCursor(self.store)

    def commit(self):
        pass


def test_sync_and_restore_roundtrip(tmp_path, monkeypatch):
    src_db = str(tmp_path / "operations.db")
    c = sqlite3.connect(src_db)
    try:
        c.execute("CREATE TABLE items (id TEXT PRIMARY KEY, val INTEGER)")
        c.execute("INSERT INTO items (id, val) VALUES ('SATNAM', 1675671400)")
        c.commit()
    finally:
        c.close()

    fake_store: dict = {}
    monkeypatch.setenv("DATABASE_URL", "postgresql://user:pass@db.example.supabase.co:5432/postgres")
    monkeypatch.setattr(pg_sync, "_connect_pg", lambda: _FakePgConn(fake_store))

    sync_res = pg_sync.sync_to_postgres(src_db)
    assert sync_res["synced"] is True
    assert sync_res["rawBytes"] > 0
    assert 1 in fake_store

    # Simulate ephemeral container reset: wipe local file and restore from Postgres
    c = sqlite3.connect(src_db)
    try:
        c.execute("DELETE FROM items")
        c.commit()
    finally:
        c.close()

    restore_res = pg_sync.restore_from_postgres(src_db)
    assert restore_res["restored"] is True

    with sqlite3.connect(src_db) as c:
        row = c.execute("SELECT id, val FROM items WHERE id='SATNAM'").fetchone()
        assert row == ("SATNAM", 1675671400)


def test_disabled_when_no_database_url(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_DB_URL", raising=False)
    assert pg_sync.is_configured() is False
    assert pg_sync.restore_from_postgres(str(tmp_path / "x.db"))["status"] == "disabled"
    assert pg_sync.sync_to_postgres(str(tmp_path / "x.db"))["status"] == "disabled"
