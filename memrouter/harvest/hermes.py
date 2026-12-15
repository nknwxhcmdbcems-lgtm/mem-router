"""Hermes 记忆源：MEMORY.md / USER.md / Obsidian Hermes记忆 / memory_system 库（只读）。"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path

from .base import Item, emit, is_env_specific, read_text, split_bullets

# 文件 → (默认类型, 置信度, 是否候选)
NOTES_MAP: dict[str, tuple[str, float, bool]] = {
    "工作偏好与规则.md": ("rule", 0.9, False),
    "用户纠正记录.md": ("lesson", 0.9, False),
    "业务与项目.md": ("fact", 0.85, False),
    "环境与机器.md": ("fact", 0.85, False),
    "自动化设施.md": ("fact", 0.85, False),
    "LLM分工与模型决策.md": ("decision", 0.85, False),
    "OA自动化约束.md": ("rule", 0.9, False),
    "行业见识.md": ("fact", 0.6, True),
    "EVOLUTION_LOG.md": ("lesson", 0.6, True),
}

FILE_CAPS = {"行业见识.md": 80, "EVOLUTION_LOG.md": 80, "业务与项目.md": 200}


def _split_entries(text: str) -> list[str]:
    entries: list[str] = []
    for block in re.split(r"^\s*§\s*$", text, flags=re.M):
        for line in block.splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                entries.append(line)
    return entries


def parse_memory_file(path: Path) -> list[Item]:
    path = Path(path)
    if not path.exists():
        return []
    items: list[Item] = []
    for entry in _split_entries(read_text(path)):
        # Hermes MEMORY 是它自己的运维指针层，跨 Agent 常驻价值低；只入库供检索。
        emit(items, entry, source_agent="hermes", source_ref=f"file:{path}",
             confidence=0.9, status="confirmed", default_kind="rule", hot=False)
    return items


def parse_user_file(path: Path) -> list[Item]:
    path = Path(path)
    if not path.exists():
        return []
    items: list[Item] = []
    for entry in _split_entries(read_text(path)):
        # 历史事故/纠正属于“教训”，可检索但不进常驻规则
        is_incident = bool(re.match(r"^【(事故|纠正|测算)", entry))
        emit(items, entry, source_agent="hermes", source_ref=f"file:{path}",
             confidence=0.9, status="confirmed", default_kind="pref",
             hot=(not is_env_specific(entry) and not is_incident and len(entry) <= 160))
    return items


def parse_notes_dir(directory: Path) -> list[Item]:
    directory = Path(directory)
    if not directory.is_dir():
        return []
    items: list[Item] = []
    for path in sorted(directory.glob("*.md")):
        meta = NOTES_MAP.get(path.name)
        if not meta:
            continue
        kind, confidence, candidate = meta
        bullets = split_bullets(read_text(path))
        cap = FILE_CAPS.get(path.name)
        if cap:
            bullets = bullets[-cap:]
        for bullet in bullets:
            emit(items, bullet, kind=kind, source_agent="hermes",
                 source_ref=f"file:{path}", confidence=confidence,
                 status="candidate" if candidate else "confirmed",
                 hot=(path.name == "工作偏好与规则.md" and not is_env_specific(bullet)
                      and len(bullet) <= 160))
    return items


KIND_MAP = {
    "profile": "pref",
    "semantic": "fact",
    "episodic": "fact",
    "procedural": "rule",
    "decision": "decision",
}


def parse_memory_system_db(path: Path) -> list[Item]:
    path = Path(path)
    if not path.exists():
        return []
    items: list[Item] = []
    try:
        conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=10)
        conn.row_factory = sqlite3.Row
        columns = {row[1] for row in conn.execute("PRAGMA table_info(memories)")}
        if not columns:
            return []
        where = "WHERE status='active'" if "status" in columns else ""
        rows = conn.execute(
            f"SELECT content, memory_type, namespace, confidence, updated_at FROM memories {where}"
        ).fetchall()
        for row in rows:
            content = (row["content"] or "").strip()
            if len(content) < 4:
                continue
            namespace = row["namespace"] or "general"
            if namespace.startswith("project/"):
                scope, project = "project", namespace.split("/", 1)[1]
            else:
                scope, project = "global", None
            emit(
                items,
                content,
                kind=KIND_MAP.get(row["memory_type"], "fact"),
                scope=scope,
                project=project,
                source_agent="hermes",
                source_ref=f"db:{path}",
                confidence=float(row["confidence"] or 0.8),
                status="confirmed",
                source_date=(row["updated_at"] or "")[:10] or None,
            )
        conn.close()
    except (sqlite3.Error, OSError):
        return items
    return items
