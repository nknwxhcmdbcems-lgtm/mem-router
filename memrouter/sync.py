"""把记忆库同步成 Obsidian 只读镜像（人看/双链），不覆盖任何手写笔记。"""
from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from pathlib import Path

from . import config, inject, recall, store

KIND_LABEL = {
    "pref": "偏好", "rule": "规则", "fact": "事实", "decision": "决策",
    "state": "状态", "lesson": "教训", "procedure": "流程", "entity": "实体",
}
STATUS_LABEL = {"confirmed": "确认", "candidate": "候选", "superseded": "旧版", "archived": "归档"}

ENTRY_BLOCK = """<!-- mem-router:start -->
## 记忆路由（自动维护，勿手改本块）

- 总览：[[记忆库/00-总览]]
- 数据库：`~/.agent-memory/mem.db`（{total} 条，最近采集 {last}）
- 命令：`mem recall "<关键词>"` / `mem add` / `mem harvest` / `mem inject --all`
<!-- mem-router:end -->"""


def _safe(name: str) -> str:
    value = re.sub(r'[\\/:*?"<>|]', "_", name or "未命名").strip()
    return value[:60] or "未命名"


def _last_harvest(stats: dict) -> str:
    last = stats.get("last_harvest")
    return str(last.get("ts", ""))[:16].replace("T", " ") if last else "未采集"


def _row_line(row: sqlite3.Row) -> str:
    sources = row["sources"] or row["source_agent"] or "?"
    date = (row["source_date"] or row["updated_at"] or "")[:10]
    status = STATUS_LABEL.get(row["status"], row["status"])
    return f"- [{status}] {row['text']}（{sources} · {date}）"


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content.rstrip() + "\n", encoding="utf-8", newline="\n")


def sync(conn: sqlite3.Connection, vault: Path | None = None,
         mirror_dir: Path | None = None, entry_file: Path | None = None) -> dict:
    vault = Path(vault) if vault else config.VAULT
    mirror = Path(mirror_dir) if mirror_dir else (vault / "AI共享记忆" / "记忆库")
    entry = Path(entry_file) if entry_file else (vault / "AI共享记忆" / "00-入口与规则.md")

    stats = store.stats(conn)
    last = _last_harvest(stats)
    rows = conn.execute(
        "SELECT * FROM memories WHERE status IN ('confirmed','candidate') "
        "ORDER BY updated_at DESC, id DESC"
    ).fetchall()

    by_kind: dict[str, list[sqlite3.Row]] = defaultdict(list)
    by_project: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for row in rows:
        by_kind[row["kind"]].append(row)
        if row["scope"] == "project" and row["project"]:
            by_project[row["project"]].append(row)

    hot = recall.hot_items(conn, budget_chars=1600)
    recent = rows[:20]

    overview: list[str] = [
        "# 共享记忆总览（自动生成）",
        "",
        "> 由 `mem sync` 生成，请勿手改。真相源：`~/.agent-memory/mem.db`。",
        "",
        "## 规模",
        f"- 总数：**{stats['total']}**（确认 {stats['confirmed']} / 候选 {stats['candidate']}"
        f" / 归档 {stats['archived']} / 旧版 {stats['superseded']}）",
        f"- 置顶：{stats['pinned']} 条；召回记录：{stats['recalls']} 次",
        f"- 最近采集：{last}",
        "",
        "## 常驻规则（会注入四端 AGENTS/MEMORY）",
    ]
    overview += [f"- {item['text']}" for item in hot] or ["- （暂无）"]
    overview += ["", "## 最近新增"]
    overview += [_row_line(row) for row in recent] or ["- （暂无）"]
    overview += ["", "## 按类型"]
    for kind, items in sorted(by_kind.items(), key=lambda pair: -len(pair[1])):
        overview.append(f"- [[主题/{_safe(kind)}]] {KIND_LABEL.get(kind, kind)}：{len(items)} 条")
    overview += ["", "## 按项目"]
    for project, items in sorted(by_project.items(), key=lambda pair: -len(pair[1])):
        overview.append(f"- [[项目/{_safe(project)}]]：{len(items)} 条")
    overview += [
        "",
        "## 来源分布",
    ]
    for source, count in sorted(stats["by_source"].items(), key=lambda pair: -pair[1]):
        overview.append(f"- {source}：{count} 条")
    overview += [
        "",
        "## 用法",
        "- 查：`mem recall \"关键词\"`（任一 agent 的 shell 都能跑）",
        "- 写：`mem add --kind decision --text \"...\"`",
        "- 维护：`mem harvest`、`mem inject --all`、`mem doctor`",
    ]
    _write(mirror / "00-总览.md", "\n".join(overview))

    for kind, items in by_kind.items():
        lines = [f"# 主题：{KIND_LABEL.get(kind, kind)}", "",
                 f"> 共 {len(items)} 条；自动生成，勿手改。", ""]
        for row in items:
            lines.append(_row_line(row))
        _write(mirror / "主题" / f"{_safe(kind)}.md", "\n".join(lines))

    for project, items in by_project.items():
        lines = [f"# 项目：{project}", "",
                 f"> 共 {len(items)} 条；自动生成，勿手改。", ""]
        for row in items:
            lines.append(_row_line(row))
        _write(mirror / "项目" / f"{_safe(project)}.md", "\n".join(lines))

    block = ENTRY_BLOCK.format(total=stats["total"], last=last)
    entry_result = None
    if entry.exists():
        try:
            entry_result = inject.apply_block(entry, block, mode="append",
                                              backup_dir=config.BACKUP_DIR)
        except inject.InjectError as exc:
            entry_result = {"error": str(exc)}
    else:
        entry_result = {"error": "entry file missing"}

    return {
        "mirror": str(mirror),
        "overview": str(mirror / "00-总览.md"),
        "files": 2 + len(by_kind) + len(by_project),
        "total": stats["total"],
        "entry": entry_result,
    }
