"""SQLite 存储层：schema、连接、初始化。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from . import config

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_meta (
  key   TEXT PRIMARY KEY,
  value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS memories (
  id           INTEGER PRIMARY KEY AUTOINCREMENT,
  text         TEXT NOT NULL,
  norm_hash    TEXT NOT NULL UNIQUE,
  kind         TEXT NOT NULL DEFAULT 'fact',
  scope        TEXT NOT NULL DEFAULT 'global',
  project      TEXT,
  mkey         TEXT,
  status       TEXT NOT NULL DEFAULT 'candidate',
  confidence   REAL NOT NULL DEFAULT 0.7,
  sensitivity  TEXT NOT NULL DEFAULT 'internal',
  source_agent TEXT,
  sources      TEXT,
  source_ref   TEXT,
  source_date  TEXT,
  pinned       INTEGER NOT NULL DEFAULT 0,
  hot          INTEGER NOT NULL DEFAULT 0,
  created_at   TEXT NOT NULL,
  updated_at   TEXT NOT NULL,
  last_used_at TEXT,
  use_count    INTEGER NOT NULL DEFAULT 0,
  expires_at   TEXT,
  supersedes   INTEGER
);
CREATE INDEX IF NOT EXISTS ix_mem_scope  ON memories(scope, project, status);
CREATE INDEX IF NOT EXISTS ix_mem_kind   ON memories(kind, status);
CREATE INDEX IF NOT EXISTS ix_mem_mkey   ON memories(mkey);
CREATE INDEX IF NOT EXISTS ix_mem_status ON memories(status);
CREATE INDEX IF NOT EXISTS ix_mem_pinned ON memories(pinned, status);
CREATE INDEX IF NOT EXISTS ix_mem_hot    ON memories(hot, status);

CREATE VIRTUAL TABLE IF NOT EXISTS mem_fts USING fts5(
  search_text,
  tokenize='unicode61 remove_diacritics 0'
);

CREATE TABLE IF NOT EXISTS retrieval_log (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  ts         TEXT NOT NULL,
  agent      TEXT,
  query      TEXT NOT NULL,
  result_ids TEXT,
  used_ids   TEXT
);
CREATE INDEX IF NOT EXISTS ix_ret_ts ON retrieval_log(ts);

CREATE TABLE IF NOT EXISTS harvest_runs (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  ts         TEXT NOT NULL,
  source     TEXT NOT NULL,
  added      INTEGER NOT NULL DEFAULT 0,
  duplicates INTEGER NOT NULL DEFAULT 0,
  skipped    INTEGER NOT NULL DEFAULT 0,
  detail     TEXT
);
"""


def connect(path: Path | str = config.DB_PATH, readonly: bool = False) -> sqlite3.Connection:
    path = Path(path)
    if readonly:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(path), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.executescript(SCHEMA)
    conn.execute(
        "INSERT OR IGNORE INTO schema_meta(key, value) VALUES('schema_version', ?)",
        (str(SCHEMA_VERSION),),
    )
    conn.commit()


def schema_version(conn: sqlite3.Connection) -> str | None:
    try:
        row = conn.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()
        return row["value"] if row else None
    except sqlite3.Error:
        return None


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?", (name,)
    ).fetchone()
    return row is not None
