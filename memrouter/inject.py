"""把热记忆写入四端“每次会话必读”文件的受控块。"""
from __future__ import annotations

import hashlib
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path

from . import config, recall, store

MARK_START = "<!-- mem-router:start -->"
MARK_END = "<!-- mem-router:end -->"


class InjectError(RuntimeError):
    pass


def count_blocks(text: str) -> int:
    return text.count(MARK_START)


def strip_block(text: str) -> str:
    start = text.find(MARK_START)
    end = text.find(MARK_END)
    if start == -1 or end == -1:
        return text
    end += len(MARK_END)
    before = text[:start].rstrip()
    after = text[end:].lstrip("\n")
    parts = [part for part in (before, after) if part]
    return "\n\n".join(parts)


def _last_harvest_label(stats: dict) -> str:
    last = stats.get("last_harvest")
    if not last:
        return "未采集"
    return str(last.get("ts", ""))[:16].replace("T", " ")


def build_block(conn: sqlite3.Connection, agent: str = "codex", budget: int = 1200,
                style: str = "full") -> str:
    stats = store.stats(conn)
    last = _last_harvest_label(stats)
    if style == "pointer":
        lines = [
            MARK_START,
            f'〈记忆路由〉跨 Agent 库 {stats["total"]} 条：历史/偏好/决策先 '
            '`mem recall "<词>"`；写 `mem add`。',
            MARK_END,
        ]
        return "\n".join(lines)

    header = [
        MARK_START,
        "## 共享记忆路由（MemRouter 自动维护，勿手改本块）",
        '- 涉及用户历史、偏好、既定决策、项目状态、业务口径时：先运行 `mem recall "<关键词>"`，不要凭印象。',
        '- 用户说“记住/以后/默认/不要再/决定”，或你做了重要决定：运行 `mem add --kind decision '
        '--text "..."`。',
        f"- 记忆库：~/.agent-memory/mem.db（{stats['total']} 条，最近采集 {last}）。"
        "禁止把密码 / Token / 身份证写入记忆。",
        "### 常驻规则",
    ]
    body_budget = max(200, budget - sum(len(line) + 1 for line in header) - len(MARK_END) - 4)
    items = recall.hot_items(conn, budget_chars=body_budget)
    lines = header + recall.format_hot_lines(items)
    lines.append(MARK_END)
    return "\n".join(lines)


def _backup(path: Path, text: str, backup_dir: Path, label: str | None = None) -> Path | None:
    if not text.strip():
        return None
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    prefix = f"{label}." if label else ""
    target = backup_dir / f"{prefix}{path.name}.{stamp}.bak"
    counter = 1
    while target.exists():
        target = backup_dir / f"{prefix}{path.name}.{stamp}-{counter}.bak"
        counter += 1
    target.write_text(text, encoding="utf-8", newline="\n")
    # 每个文件只留最近 10 份
    siblings = sorted(backup_dir.glob(f"{prefix}{path.name}.*.bak"))
    for old in siblings[:-10]:
        try:
            old.unlink()
        except OSError:
            pass
    return target


def apply_block(path: Path | str, block: str, mode: str = "prepend",
                backup_dir: Path | str | None = None, dry_run: bool = False,
                label: str | None = None) -> dict:
    path = Path(path)
    backup_dir = Path(backup_dir) if backup_dir else config.BACKUP_DIR
    original = ""
    if path.exists():
        try:
            original = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError as exc:
            raise InjectError(f"{path} 不是 UTF-8 文本：{exc}") from exc

    starts = original.count(MARK_START)
    ends = original.count(MARK_END)
    if starts != ends or starts > 1:
        raise InjectError(
            f"{path} 的受控块标记不成对（start={starts}, end={ends}），为避免破坏内容已停止"
        )

    if starts == 1:
        start = original.index(MARK_START)
        end = original.index(MARK_END) + len(MARK_END)
        updated = original[:start] + block + original[end:]
        action = "replaced"
    elif mode == "prepend":
        updated = block + "\n\n" + original.lstrip("\n") if original.strip() else block + "\n"
        action = "inserted"
    else:
        updated = original.rstrip("\n") + "\n\n" + block + "\n" if original.strip() else block + "\n"
        action = "inserted"

    changed = updated != original
    result = {
        "path": str(path),
        "action": action,
        "changed": changed,
        "block_hash": hashlib.sha1(block.encode("utf-8")).hexdigest()[:12],
        "backup": None,
        "dry_run": dry_run,
    }
    if not changed or dry_run:
        return result

    path.parent.mkdir(parents=True, exist_ok=True)
    if original.strip():
        backup = _backup(path, original, backup_dir, label=label)
        result["backup"] = str(backup) if backup else None

    tmp = path.with_name(path.name + ".mem-router.tmp")
    tmp.write_text(updated, encoding="utf-8", newline="\n")
    os.replace(tmp, path)
    return result


def apply_all(conn: sqlite3.Connection, targets: list[dict] | None = None,
              dry_run: bool = False) -> list[dict]:
    targets = targets or config.INJECT_TARGETS
    results = []
    for target in targets:
        block = build_block(
            conn,
            agent=target["agent"],
            budget=target.get("budget", 1200),
            style=target.get("style", "full"),
        )
        try:
            outcome = apply_block(
                target["path"], block, mode=target.get("mode", "prepend"),
                backup_dir=config.BACKUP_DIR, dry_run=dry_run, label=target["agent"],
            )
        except (InjectError, OSError) as exc:
            outcome = {
                "path": str(target["path"]),
                "action": "error",
                "changed": False,
                "error": str(exc),
            }
        outcome["agent"] = target["agent"]
        results.append(outcome)
    return results


def doctor(conn: sqlite3.Connection, targets: list[dict] | None = None) -> list[dict]:
    targets = targets or config.INJECT_TARGETS
    report = []
    for target in targets:
        path = Path(target["path"])
        entry = {
            "agent": target["agent"],
            "path": str(path),
            "ok": False,
            "markers": 0,
            "reason": "",
        }
        if not path.exists():
            entry["reason"] = "missing"
            report.append(entry)
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            entry["reason"] = "not_utf8"
            report.append(entry)
            continue
        entry["markers"] = count_blocks(text)
        if entry["markers"] != 1:
            entry["reason"] = "markers"
            report.append(entry)
            continue
        expected = build_block(
            conn,
            agent=target["agent"],
            budget=target.get("budget", 1200),
            style=target.get("style", "full"),
        )
        start = text.find(MARK_START)
        end = text.find(MARK_END) + len(MARK_END)
        actual = text[start:end]
        if actual.strip() == expected.strip():
            entry["ok"] = True
        else:
            entry["reason"] = "drift"
        report.append(entry)
    return report
