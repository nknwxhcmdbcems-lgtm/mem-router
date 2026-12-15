"""采集编排：把各 agent 的原生记忆灌进共享库（幂等）。"""
from __future__ import annotations

import sqlite3
from pathlib import Path

from .. import config, store
from . import claude_code, codex, cursor, hermes, obsidian, workbuddy
from .base import Item


def collect(source: str, overrides: dict) -> list[Item]:
    override = overrides.get(source)
    if source == "hermes":
        base = Path(override) if override else config.HERMES_HOME / "memories"
        if base.is_file():
            return hermes.parse_memory_file(base)
        return hermes.parse_memory_file(base / "MEMORY.md") + hermes.parse_user_file(
            base / "USER.md"
        )
    if source == "hermes_notes":
        directory = Path(override) if override else config.VAULT / "Hermes记忆"
        return hermes.parse_notes_dir(directory)
    if source == "hermes_db":
        path = Path(override) if override else (
            config.HERMES_HOME / "memory_system" / "data" / "memory.db"
        )
        return hermes.parse_memory_system_db(path)
    if source == "codex":
        directory = Path(override) if override else config.HOME / ".codex" / "memories"
        return codex.parse(directory)
    if source == "claude_code":
        directory = Path(override) if override else config.CLAUDE_HOME
        return claude_code.parse(directory)
    if source == "cursor":
        directory = Path(override) if override else config.CURSOR_HOME
        return cursor.parse(directory)
    if source == "workbuddy":
        directory = Path(override) if override else config.HOME / ".workbuddy-ai"
        return workbuddy.parse(directory)
    if source == "obsidian":
        directory = Path(override) if override else config.VAULT
        return obsidian.parse(directory)
    return []


def run(conn: sqlite3.Connection, sources: list[str] | None = None,
        overrides: dict | None = None) -> dict:
    sources = sources or config.load_config()["harvest_sources"]
    overrides = overrides or {}
    totals = {
        "added": 0,
        "duplicates": 0,
        "near_duplicates": 0,
        "skipped": 0,
        "sources": {},
    }
    for source in sources:
        items = collect(source, overrides)
        added = duplicates = near = skipped = 0
        for item in items:
            result = store.add(
                conn,
                item.text,
                kind=item.kind,
                scope=item.scope,
                project=item.project,
                mkey=item.mkey,
                status=item.status,
                confidence=item.confidence,
                source_agent=item.source_agent,
                source_ref=item.source_ref,
                source_date=item.source_date,
                hot=item.hot,
            )
            if result.action == "added":
                added += 1
            elif result.action == "duplicate":
                duplicates += 1
            elif result.action == "near_duplicate":
                near += 1
                duplicates += 1
            else:
                skipped += 1
        detail = f"items={len(items)} near={near}"
        conn.execute(
            "INSERT INTO harvest_runs(ts, source, added, duplicates, skipped, detail) "
            "VALUES (?,?,?,?,?,?)",
            (store.now_iso(), source, added, duplicates, skipped, detail),
        )
        conn.commit()
        totals["added"] += added
        totals["duplicates"] += duplicates
        totals["near_duplicates"] += near
        totals["skipped"] += skipped
        totals["sources"][source] = {
            "items": len(items),
            "added": added,
            "duplicates": duplicates,
            "near_duplicates": near,
            "skipped": skipped,
        }
    totals["promoted"] = store.promote(conn)
    return totals
