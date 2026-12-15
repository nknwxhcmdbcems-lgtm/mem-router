"""WorkBuddy 记忆源：~/.workbuddy-ai/{MEMORY,USER}.md。"""
from __future__ import annotations

from pathlib import Path

from .base import Item, emit, is_env_specific, read_text, split_bullets, split_sections


def _kind_for_section(title: str) -> str | None:
    if "指令" in title:
        return "rule"
    if "业务" in title or "口径" in title:
        return "fact"
    if "偏好" in title:
        return "pref"
    if "项目" in title:
        return "state"
    if "身份" in title or "职业" in title:
        return "fact"
    return None


def parse(workbuddy_dir: Path) -> list[Item]:
    workbuddy_dir = Path(workbuddy_dir)
    if not workbuddy_dir.is_dir():
        return []
    items: list[Item] = []
    for name in ("MEMORY.md", "USER.md"):
        path = workbuddy_dir / name
        if not path.exists():
            continue
        for title, body in split_sections(read_text(path)):
            kind = _kind_for_section(title)
            for bullet in split_bullets(body):
                emit(items, bullet, kind=kind, source_agent="workbuddy",
                     source_ref=f"file:{path}", confidence=0.9, status="confirmed",
                     hot=("指令" in title and not is_env_specific(bullet)
                          and len(bullet) <= 160))
    return items
