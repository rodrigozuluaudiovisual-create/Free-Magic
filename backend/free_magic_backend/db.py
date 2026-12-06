"""SQLite: biblioteca, fila de processamento e configurações."""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 2

SCHEMA = """
CREATE TABLE IF NOT EXISTS settings (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assets (
  id          TEXT PRIMARY KEY,
  kind        TEXT NOT NULL CHECK (kind IN ('image', 'video')),
  role        TEXT NOT NULL CHECK (role IN ('original', 'processed')),
  path        TEXT NOT NULL,
  name        TEXT NOT NULL,
  format      TEXT NOT NULL,
  width       INTEGER,
  height      INTEGER,
  size_bytes  INTEGER NOT NULL,
  sha256      TEXT NOT NULL,
  parent_id   TEXT REFERENCES assets(id),
  job_id      TEXT,
  created_at  TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_assets_sha ON assets(sha256);
CREATE INDEX IF NOT EXISTS idx_assets_created ON assets(created_at);

CREATE TABLE IF NOT EXISTS jobs (
  id               TEXT PRIMARY KEY,
  type             TEXT NOT NULL,
  input_asset_id   TEXT REFERENCES assets(id),
  file_name        TEXT NOT NULL,
  model            TEXT,
  params           TEXT NOT NULL,
  status           TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed','cancelled')),
  progress         REAL NOT NULL DEFAULT 0,
  message          TEXT,
  error            TEXT,
  output_asset_id  TEXT REFERENCES assets(id),
  retry_of         TEXT,
  created_at       TEXT NOT NULL,
  started_at       TEXT,
  finished_at      TEXT
);
CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status, created_at);

CREATE TABLE IF NOT EXISTS installed_models (
  model_id     TEXT PRIMARY KEY,
  version      TEXT NOT NULL,
  dir          TEXT NOT NULL,
  files        TEXT NOT NULL,
  size_bytes   INTEGER NOT NULL,
  installed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS operations (
  id           TEXT PRIMARY KEY,
  kind         TEXT NOT NULL CHECK (kind IN ('model_download', 'runtime_install')),
  target       TEXT NOT NULL,
  label        TEXT NOT NULL,
  status       TEXT NOT NULL CHECK (status IN ('queued','running','completed','failed','cancelled')),
  bytes_done   INTEGER NOT NULL DEFAULT 0,
  bytes_total  INTEGER,
  message      TEXT,
  error        TEXT,
  created_at   TEXT NOT NULL,
  started_at   TEXT,
  finished_at  TEXT
);
"""


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


class Database:
    """Conexão única protegida por lock (o volume de escrita é baixo; simplicidade > concorrência)."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()
        with self._lock:
            self._conn.execute("PRAGMA journal_mode=WAL")
            self._conn.execute("PRAGMA foreign_keys=ON")
            self._conn.executescript(SCHEMA)
            self._conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    def execute(self, sql: str, params: Iterable[Any] = ()) -> int:
        with self._lock:
            return self._conn.execute(sql, tuple(params)).rowcount

    def query(self, sql: str, params: Iterable[Any] = ()) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, tuple(params)).fetchall()]

    def query_one(self, sql: str, params: Iterable[Any] = ()) -> dict[str, Any] | None:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    # --- settings ---
    def get_setting(self, key: str) -> Any | None:
        row = self.query_one("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(row["value"]) if row else None

    def set_setting(self, key: str, value: Any) -> None:
        self.execute(
            "INSERT INTO settings(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value",
            (key, json.dumps(value)),
        )

    def close(self) -> None:
        with self._lock:
            self._conn.close()
