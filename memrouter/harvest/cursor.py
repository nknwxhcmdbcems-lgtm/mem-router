"""Cursor 原生规则与记忆采集：.cursor/rules/*.{mdc,md} 与 .cursorrules。"""
from __future__ import annotations

import re
from pathlib import Path

from .. import inject
from .base import Item, emit, is_env_specific, read_text, split_bullets, split_sections

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)


def _strip_frontmatter(text: str) -> tuple[dict[str, str], str]:
    match = FRONTMATTER_RE.match(text)
    if not match:
        return {}, text
    meta: dict[str, str] = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip("\"'")
    return meta, text[match.end():]


def _kind_from_section(title: str) -> str:
    lowered = title.lower()
    if any(k in lowered for k in ("pref", "style", "tone", "偏好", "风格")):
        return "pref"
    if any(k in lowered for k in ("decision", "arch", "决策", "架构")):
        return "decision"
    if any(k in lowered for k in ("avoid", "pitfall", "lesson", "禁止", "避坑")):
        return "lesson"
    return "rule"


def _parse_rule_file(path: Path) -> list[Item]:
    raw = inject.strip_block(read_text(path))
    meta, body = _strip_frontmatter(raw)
    if not body.strip():
        return []
    always_apply = meta.get("alwaysapply", "").lower() == "true"

    items: list[Item] = []
    sections = split_sections(body)
    if sections:
        for title, sec_body in sections:
            kind = _kind_from_section(title)
            for bullet in split_bullets(sec_body):
                emit(
                    items,
                    bullet,
                    kind=kind,
                    source_agent="cursor",
                    source_ref=f"file:{path}",
                    confidence=0.82,
                    status="confirmed",
                    hot=(always_apply and kind in ("pref", "rule")
                         and not is_env_specific(bullet) and len(bullet) <= 180),
                )
    else:
        for bullet in split_bullets(body):
            emit(
                items,
                bullet,
                kind="rule",
                source_agent="cursor",
                source_ref=f"file:{path}",
                confidence=0.82,
                status="confirmed",
                hot=(always_apply and not is_env_specific(bullet) and len(bullet) <= 180),
            )
    return items


def parse(cursor_home: Path) -> list[Item]:
    cursor_home = Path(cursor_home)
    if not cursor_home.is_dir():
        return []
    items: list[Item] = []

    rules_dir = cursor_home / "rules"
    if rules_dir.is_dir():
        for rule_file in sorted(list(rules_dir.glob("*.mdc")) + list(rules_dir.glob("*.md"))):
            items.extend(_parse_rule_file(rule_file))

    legacy = cursor_home / ".cursorrules"
    if legacy.is_file():
        items.extend(_parse_rule_file(legacy))

    return items
