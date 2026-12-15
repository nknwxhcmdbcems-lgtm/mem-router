"""Obsidian AI共享记忆：正式事实、决策记录、当前上下文、收件箱。"""
from __future__ import annotations

from pathlib import Path

from .base import (
    Item,
    emit,
    is_env_specific,
    project_from_path,
    read_text,
    split_bullets,
    split_sections,
)


_MAX_SECTION_CHARS = 1200


def _join_bullets(bullets: list[str]) -> str:
    """拼段落：上一条以冒号/句末标点结尾时直接接；否则用「；」分隔。

    收件箱笔记里常见「父条目：+ 缩进子列表」的写法（如「…串行出多张，每张：」+ 1./2./3.），
    扁平化后如果一律用「；」连，会拼出「每张：；上传参考图」这种断句。
    """
    out = ""
    for bullet in bullets:
        if not out:
            out = bullet
        elif out.endswith(("：", ":", "。", "！", "？", ".", "!", "?")):
            out += bullet
        else:
            out += "；" + bullet
    return out


def _merge_section(title: str, bullets: list[str]) -> list[str]:
    """把一个 ## 段内的 bullet 合并成尽量少的条目。

    2026-10-19：收件箱原来按 bullet 逐条入库，一篇清单式归档笔记会炸成十几条
    碎片（奥妙图包那篇 = 16 条，单看「填 prompt」这种碎片毫无意义）。
    现在按 ## 分段、段内合并；单段过长时按条目边界切块，避免一条撑爆召回。
    """
    merged: list[str] = []
    buffer: list[str] = []
    size = 0
    prefix = f"【{title}】" if title else ""

    def flush() -> None:
        nonlocal buffer, size
        if buffer:
            merged.append(prefix + _join_bullets(buffer))
            buffer = []
            size = 0

    for bullet in bullets:
        extra = len(bullet) + (1 if buffer else 0)
        if buffer and size + extra > _MAX_SECTION_CHARS:
            flush()
        buffer.append(bullet)
        size += extra
    flush()
    return merged


def parse(vault_dir: Path) -> list[Item]:
    vault = Path(vault_dir)
    shared = vault / "AI共享记忆"
    if not shared.is_dir():
        return []
    items: list[Item] = []

    facts = shared / "01-已确认共享事实.md"
    if facts.exists():
        for bullet in split_bullets(read_text(facts)):
            emit(items, bullet, kind="rule", source_agent="obsidian",
                 source_ref=f"file:{facts}", confidence=0.9, status="confirmed",
                 hot=not is_env_specific(bullet) and len(bullet) <= 160)

    decisions = shared / "02-决策记录.md"
    if decisions.exists():
        for bullet in split_bullets(read_text(decisions)):
            emit(items, bullet, kind="decision", source_agent="obsidian",
                 source_ref=f"file:{decisions}", confidence=0.9, status="confirmed")

    contexts = shared / "当前上下文"
    if contexts.is_dir():
        for path in sorted(contexts.glob("*.md")):
            project = project_from_path(path)
            for bullet in split_bullets(read_text(path)):
                emit(items, bullet, kind="state", scope="project", project=project,
                     source_agent="obsidian", source_ref=f"file:{path}",
                     confidence=0.8, status="confirmed")

    inbox = shared / "收件箱"
    if inbox.is_dir():
        for path in sorted(inbox.rglob("*.md")):
            if path.name.upper() == "README.MD":
                continue
            for title, body in split_sections(read_text(path)):
                for merged in _merge_section(title, split_bullets(body)):
                    emit(items, merged, source_agent="obsidian",
                         source_ref=f"file:{path}", confidence=0.5,
                         status="candidate")
    return items
