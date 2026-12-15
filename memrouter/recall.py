"""召回：FTS 检索 + 业务排序 + 紧凑上下文格式化。"""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime

from . import store
from . import tokenize as tk

STATUS_LABEL = {"confirmed": "确认", "candidate": "候选", "superseded": "旧版", "archived": "归档"}
SCOPE_LABEL = {"global": "全局", "project": "项目", "agent": "Agent", "code": "代码", "tool": "工具"}


def _days_since(iso: str | None) -> float:
    if not iso:
        return 999.0
    try:
        return max(0.0, (datetime.now() - datetime.fromisoformat(iso)).total_seconds() / 86400)
    except ValueError:
        return 999.0


def _rescore(row: sqlite3.Row, bm25: float, project: str | None) -> float:
    score = -bm25
    score += 3.0 if row["pinned"] else 0.0
    score += 2.0 if project and row["project"] == project else 0.0
    score += 1.2 if row["scope"] == "global" else 0.0
    score += 1.0 if row["status"] == "confirmed" else 0.0
    score += 0.5 * math.log1p(row["use_count"] or 0)
    score += max(0.0, 0.6 - _days_since(row["updated_at"]) / 180.0)
    if row["status"] == "candidate":
        score -= 0.2
    return score


def _fetch(conn: sqlite3.Connection, where: str, params: tuple, limit: int = 80):
    sql = (
        "SELECT m.*, bm25(mem_fts) AS bm25 FROM mem_fts "
        "JOIN memories m ON m.id = mem_fts.rowid "
        f"WHERE {where} ORDER BY bm25 LIMIT ?"
    )
    return conn.execute(sql, (*params, limit)).fetchall()


def search(conn: sqlite3.Connection, query: str, k: int = 8, project: str | None = None,
           include_archived: bool = False, agent: str | None = None,
           log: bool = True) -> list[dict]:
    query = (query or "").strip()
    if not query:
        return []

    project_filter = " AND (m.scope='global' OR m.project IS NULL OR m.project=?)"
    project_params: tuple = (project,) if project else ()
    base = "m.status != 'superseded'"
    if not include_archived:
        base += " AND m.status != 'archived'"

    rows: list[sqlite3.Row] = []
    match = tk.fts_query(query, operator="AND")
    if match:
        rows = _fetch(conn, f"{base} AND mem_fts MATCH ?{project_filter if project else ''}",
                      (match, *project_params))
    if not rows:
        relaxed = tk.fts_query(query, operator="OR")
        if relaxed:
            rows = _fetch(conn, f"{base} AND mem_fts MATCH ?{project_filter if project else ''}",
                          (relaxed, *project_params))
    if not rows:
        like = f"%{query}%"
        rows = _fetch(conn, f"{base} AND m.text LIKE ?{project_filter if project else ''}",
                      (like, *project_params))

    scored = []
    for row in rows:
        scored.append((_rescore(row, row["bm25"], project), row))
    scored.sort(key=lambda pair: pair[0], reverse=True)

    results: list[dict] = []
    for score, row in scored:
        if len(results) >= k:
            break
        # 结果内部再去一次近似重复，避免同一规则换皮占满名额
        if any(tk.similarity(row["text"], item["text"]) >= 0.9 for item in results):
            continue
        item = dict(row)
        item["score"] = round(score, 4)
        results.append(item)

    if log:
        conn.execute(
            "INSERT INTO retrieval_log(ts, agent, query, result_ids) VALUES (?,?,?,?)",
            (store.now_iso(), agent, query, json.dumps([r["id"] for r in results])),
        )
        conn.commit()
    return results


def _overlap(left: str, right: str) -> tuple[float, int]:
    """overlap coefficient：长文与短文同主题时比 Jaccard 更稳。"""
    a = set(tk.tokens(left))
    b = set(tk.tokens(right))
    if not a or not b:
        return 0.0, 0
    inter = a & b
    return len(inter) / min(len(a), len(b)), len(inter)


def group_results(results: list[dict], min_overlap: float = 0.5,
                  min_shared: int = 4) -> list[list[dict]]:
    """把“同一件事的多种说法”折叠成一组，保留排名最高的一条。"""
    groups: list[list[dict]] = []
    for item in results:
        placed = False
        for group in groups:
            ratio, shared = _overlap(item["text"], group[0]["text"])
            if ratio >= min_overlap and shared >= min_shared:
                group.append(item)
                placed = True
                break
        if not placed:
            groups.append([item])
    return groups


def _sources_of(item: dict) -> list[str]:
    raw = item.get("sources") or item.get("source_agent") or ""
    return [part for part in raw.split(",") if part]


def format_results(results: list[dict], query: str, total: int, project: str | None = None) -> str:
    if not results:
        return (
            f"mem · 没有命中「{query}」（库 {total} 条）。\n"
            "换更具体的关键词；确实没有就按当前信息回答，不要推断补齐。"
        )
    groups = group_results(results)
    head = f"mem · 命中 {len(results)} / 库 {total}"
    if len(groups) < len(results):
        head += f" · 归并 {len(groups)} 组"
    if project:
        head += f" · 项目={project}"
    lines = [head]
    for index, group in enumerate(groups, 1):
        item = group[0]
        status = STATUS_LABEL.get(item["status"], item["status"])
        scope = SCOPE_LABEL.get(item["scope"], item["scope"])
        if item["scope"] == "project" and item["project"]:
            scope += f":{item['project']}"
        body = item["text"]
        if len(body) > 200:
            body = body[:197] + "…"
        sources = item.get("sources") or item.get("source_agent") or "?"
        date = (item.get("source_date") or item.get("updated_at") or "")[:10]
        lines.append(f"{index}. [{status}·{item['kind']}·{scope}] {body}（{sources} · {date}）")
        if len(group) > 1:
            merged: list[str] = []
            for member in group:
                for source in _sources_of(member):
                    if source not in merged:
                        merged.append(source)
            lines.append(f"   ↳ 另有 {len(group) - 1} 条同主题（{'/'.join(merged)}）")
    lines.append('提示：要更多用 mem recall "更具体的关键词"；写入用 mem add。')
    return "\n".join(lines)


def format_results_json(results: list[dict], query: str) -> str:
    return json.dumps({"query": query, "results": results}, ensure_ascii=False, indent=2)


def hot_items(conn: sqlite3.Connection, budget_chars: int = 1200,
              max_items: int = 15) -> list[dict]:
    """常驻注入用：人工置顶 + 采集时标记的全局规则/偏好。"""
    rows = conn.execute(
        """SELECT * FROM memories
           WHERE status='confirmed' AND (pinned=1 OR hot=1)
           ORDER BY pinned DESC, confidence DESC, id ASC
           LIMIT 60"""
    ).fetchall()
    items: list[dict] = []
    used = 0
    for row in rows:
        if len(items) >= max_items:
            break
        text = row["text"]
        if len(text) > 180:
            text = text[:177] + "…"
        # 常驻块里同一主题只留一条，避免四种说法占满预算
        if any(_overlap(text, kept["text"])[0] >= 0.5
               and _overlap(text, kept["text"])[1] >= 4 for kept in items):
            continue
        cost = len(text) + 8
        if items and used + cost > budget_chars:
            break
        item = dict(row)
        item["text"] = text
        items.append(item)
        used += cost
    return items


def format_hot_lines(items: list[dict]) -> list[str]:
    return [f"- {item['text']}" for item in items]
