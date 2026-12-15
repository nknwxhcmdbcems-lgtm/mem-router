"""Codex 原生记忆：memory_summary.md 全收 + MEMORY.md 只收偏好/可复用知识/教训。"""
from __future__ import annotations

import re
from pathlib import Path

from .base import Item, emit, is_env_specific, read_text, split_bullets, split_sections

SECTION_KINDS = {
    "user preferences": "pref",
    "reusable knowledge": "fact",
    "failures": "lesson",
}


def _project_from_applies(line: str) -> str | None:
    match = re.search(r"cwd=([^;,\n]+)", line)
    if not match:
        return None
    parts = [part for part in re.split(r"[\\/]", match.group(1).strip()) if part]
    return parts[-1] if parts else None


def _summary_items(path: Path) -> list[Item]:
    items: list[Item] = []
    for title, body in split_sections(read_text(path)):
        lowered = title.lower()
        if "user preferences" in lowered:
            kind = "pref"
        elif "general tips" in lowered:
            kind = "rule"
        elif "user profile" in lowered:
            kind = "fact"
        else:
            continue
        for bullet in split_bullets(body):
            emit(items, bullet, kind=kind, source_agent="codex",
                 source_ref=f"file:{path}", confidence=0.85, status="confirmed",
                 hot=(kind in ("pref", "rule") and not is_env_specific(bullet)
                      and len(bullet) <= 180))
    return items


def _memory_items(path: Path) -> list[Item]:
    items: list[Item] = []
    text = read_text(path)
    parts = re.split(r"^# Task Group:\s*(.+)$", text, flags=re.M)
    for index in range(1, len(parts), 2):
        body = parts[index + 1] if index + 1 < len(parts) else ""
        applies = re.search(r"^applies_to:\s*(.+)$", body, flags=re.M)
        project = _project_from_applies(applies.group(1)) if applies else None
        scope = "project" if project else "global"
        for section, section_body in split_sections(body):
            lowered = section.lower()
            kind = None
            for key, value in SECTION_KINDS.items():
                if key in lowered:
                    kind = value
                    break
            if not kind:
                continue
            for bullet in split_bullets(section_body):
                emit(items, bullet, kind=kind, scope=scope, project=project,
                     source_agent="codex", source_ref=f"file:{path}",
                     confidence=0.8, status="confirmed")
    return items


def parse(memories_dir: Path) -> list[Item]:
    memories_dir = Path(memories_dir)
    if not memories_dir.is_dir():
        return []
    items: list[Item] = []
    summary = memories_dir / "memory_summary.md"
    if summary.exists():
        items.extend(_summary_items(summary))
    memory = memories_dir / "MEMORY.md"
    if memory.exists():
        items.extend(_memory_items(memory))
    return items
