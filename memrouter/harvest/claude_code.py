"""Claude Code 原生记忆采集：CLAUDE.md + projects/*/memory/*.md。"""
from __future__ import annotations

import re
from pathlib import Path

from .. import inject
from .base import Item, emit, is_env_specific, read_text, split_bullets, split_sections

FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n?", re.S)

TYPE_TO_KIND = {
    "user": "pref",
    "feedback": "rule",
    "project": "state",
    "reference": "fact",
    "decision": "decision",
}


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


def _kind_from_section(title: str, default: str = "rule") -> str:
    lowered = title.lower()
    if any(k in lowered for k in ("pref", "style", "偏好", "风格")):
        return "pref"
    if any(k in lowered for k in ("decision", "arch", "决策", "架构")):
        return "decision"
    if any(k in lowered for k in ("pitfall", "lesson", "avoid", "教训", "避坑")):
        return "lesson"
    if any(k in lowered for k in ("fact", "ref", "context", "事实", "参考")):
        return "fact"
    return default


def _project_from_dir(project_dir: Path) -> str | None:
    name = project_dir.name.strip("-_ ")
    if not name:
        return None
    parts = [p for p in re.split(r"[-_]+", name) if p]
    return parts[-1] if parts else name


def _parse_claude_md(path: Path) -> list[Item]:
    raw = inject.strip_block(read_text(path))
    if not raw.strip():
        return []
    items: list[Item] = []
    for title, body in split_sections(raw):
        kind = _kind_from_section(title, default="rule")
        for bullet in split_bullets(body):
            emit(
                items,
                bullet,
                kind=kind,
                source_agent="claude_code",
                source_ref=f"file:{path}",
                confidence=0.85,
                status="confirmed",
                hot=(kind in ("pref", "rule") and not is_env_specific(bullet) and len(bullet) <= 180),
            )
    return items


def _parse_project_memory_file(path: Path, project: str | None) -> list[Item]:
    raw = inject.strip_block(read_text(path))
    meta, body = _strip_frontmatter(raw)
    if not body.strip():
        return []
    mem_type = meta.get("type", "").lower()
    default_kind = TYPE_TO_KIND.get(mem_type, "fact")
    scope = "project" if project and mem_type != "user" else "global"

    items: list[Item] = []
    sections = split_sections(body)
    if sections:
        for title, sec_body in sections:
            kind = _kind_from_section(title, default=default_kind)
            for bullet in split_bullets(sec_body):
                emit(
                    items,
                    bullet,
                    kind=kind,
                    scope=scope,
                    project=project if scope == "project" else None,
                    source_agent="claude_code",
                    source_ref=f"file:{path}",
                    confidence=0.82,
                    status="confirmed",
                    hot=(mem_type in ("user", "feedback") and not is_env_specific(bullet) and len(bullet) <= 180),
                )
    else:
        for bullet in split_bullets(body):
            emit(
                items,
                bullet,
                kind=default_kind,
                scope=scope,
                project=project if scope == "project" else None,
                source_agent="claude_code",
                source_ref=f"file:{path}",
                confidence=0.82,
                status="confirmed",
                hot=(mem_type in ("user", "feedback") and not is_env_specific(bullet) and len(bullet) <= 180),
            )
    return items


def parse(claude_home: Path) -> list[Item]:
    claude_home = Path(claude_home)
    if not claude_home.is_dir():
        return []
    items: list[Item] = []

    claude_md = claude_home / "CLAUDE.md"
    if claude_md.is_file():
        items.extend(_parse_claude_md(claude_md))

    projects_dir = claude_home / "projects"
    if projects_dir.is_dir():
        for proj_dir in sorted(projects_dir.iterdir()):
            mem_dir = proj_dir / "memory"
            if not mem_dir.is_dir():
                continue
            project = _project_from_dir(proj_dir)
            for md_file in sorted(mem_dir.glob("*.md")):
                items.extend(_parse_project_memory_file(md_file, project))

    return items
