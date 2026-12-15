"""记忆条目写入、去重、合并、晋升、衰减。"""
from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timedelta

from . import tokenize as tk

KINDS = {"pref", "rule", "fact", "decision", "state", "lesson", "procedure", "entity"}
SCOPES = {"global", "project", "agent", "code", "tool"}

NEAR_DUPLICATE_THRESHOLD = 0.86

_SECRET_ASSIGN_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|pwd|cookie|authorization)\s*[:=]\s*\S{8,}"
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(sk-[a-z0-9]{12,}|ghp_[a-z0-9]{12,}|gho_[a-z0-9]{12,}|xox[baprs]-[a-z0-9-]{10,})\b"
)
_SECRET_HINT_RE = re.compile(r"(身份证|银行卡|信用卡|验证码|支付密码|私钥)")


@dataclass
class AddResult:
    id: int | None
    action: str  # added | duplicate | near_duplicate | secret_rejected | too_short | invalid


def now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def clean_text(value: str) -> str:
    """去掉 markdown 装饰和多余空白，保留正文。"""
    text = value or ""
    text = re.sub(r"^\s*[-*+]\s+", "", text)
    text = re.sub(r"^\s*\d+[.)]\s+", "", text)
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = text.replace("**", "").replace("__", "").replace("`", "")
    text = re.sub(r"\s+", " ", text)
    return text.strip(" \t-—·:：;；")


def looks_secret(text: str) -> bool:
    if _SECRET_ASSIGN_RE.search(text) or _SECRET_VALUE_RE.search(text):
        return True
    # 只有“提示词 + 长数字/长串”同时出现才拒绝，避免误杀“验证码不得写入”这类规则。
    if _SECRET_HINT_RE.search(text) and re.search(r"\b\d{6,}\b|\b[a-zA-Z0-9]{20,}\b", text):
        return True
    return False


def _split_sources(value: str | None) -> list[str]:
    return [s for s in (value or "").split(",") if s]


def _corroborate(conn: sqlite3.Connection, row: sqlite3.Row, source_agent: str | None,
                 source_ref: str | None, now: str) -> None:
    sources = set(_split_sources(row["sources"] or row["source_agent"]))
    if source_agent:
        sources.add(source_agent)
    merged = ",".join(sorted(sources))
    if merged != (row["sources"] or ""):
        conn.execute(
            "UPDATE memories SET sources=?, confidence=MIN(0.99, confidence+0.03) WHERE id=?",
            (merged, row["id"]),
        )
        conn.commit()


def _find_near_duplicate(conn: sqlite3.Connection, text: str, kind: str, scope: str,
                         project: str | None) -> sqlite3.Row | None:
    rows = conn.execute(
        """SELECT * FROM memories
           WHERE kind=? AND scope=? AND status IN ('confirmed','candidate')
             AND project IS ?
           ORDER BY id DESC LIMIT 300""",
        (kind, scope, project),
    ).fetchall()
    for row in rows:
        if tk.similarity(text, row["text"]) >= NEAR_DUPLICATE_THRESHOLD:
            return row
    return None


def add(conn: sqlite3.Connection, text: str, kind: str = "fact", scope: str = "global",
        project: str | None = None, mkey: str | None = None, status: str = "candidate",
        confidence: float = 0.7, sensitivity: str = "internal",
        source_agent: str = "user", source_ref: str = "manual",
        source_date: str | None = None, pinned: bool = False, hot: bool = False,
        now: str | None = None) -> AddResult:
    now = now or now_iso()
    text = clean_text(text)
    if len(text) < 4:
        return AddResult(None, "too_short")
    if looks_secret(text):
        return AddResult(None, "secret_rejected")
    if kind not in KINDS:
        return AddResult(None, "invalid")
    if scope not in SCOPES:
        return AddResult(None, "invalid")
    if status not in {"candidate", "confirmed"}:
        status = "candidate"

    norm_hash = tk.norm_hash(text)
    existing = conn.execute("SELECT * FROM memories WHERE norm_hash=?", (norm_hash,)).fetchone()
    if existing:
        _corroborate(conn, existing, source_agent, source_ref, now)
        return AddResult(existing["id"], "duplicate")

    supersedes = None
    if mkey:
        old = conn.execute(
            """SELECT id FROM memories
               WHERE mkey=? AND status IN ('confirmed','candidate')
               ORDER BY id DESC LIMIT 1""",
            (mkey,),
        ).fetchone()
        if old:
            supersedes = old["id"]
            conn.execute(
                "UPDATE memories SET status='superseded', updated_at=? WHERE id=?",
                (now, old["id"]),
            )

    near = _find_near_duplicate(conn, text, kind, scope, project)
    if near:
        _corroborate(conn, near, source_agent, source_ref, now)
        return AddResult(near["id"], "near_duplicate")

    cursor = conn.execute(
        """INSERT INTO memories
           (text, norm_hash, kind, scope, project, mkey, status, confidence, sensitivity,
            source_agent, sources, source_ref, source_date, pinned, hot,
            created_at, updated_at, supersedes)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (text, norm_hash, kind, scope, project, mkey, status, confidence, sensitivity,
         source_agent, source_agent or "", source_ref, source_date or now[:10],
         1 if pinned else 0, 1 if hot else 0, now, now, supersedes),
    )
    memory_id = cursor.lastrowid
    conn.execute(
        "INSERT INTO mem_fts(rowid, search_text) VALUES (?, ?)",
        (memory_id, tk.search_text(text)),
    )
    conn.commit()
    return AddResult(memory_id, "added")


def set_key(conn: sqlite3.Connection, key: str, value: str, kind: str = "pref",
            scope: str = "global", source_agent: str = "user") -> AddResult:
    """同 key 覆盖写入：旧条 superseded，新条取代。"""
    return add(conn, value, kind=kind, scope=scope, mkey=key, status="confirmed",
               confidence=0.95, source_agent=source_agent, source_ref="mem set")


def mark_used(conn: sqlite3.Connection, ids: list[int]) -> int:
    if not ids:
        return 0
    now = now_iso()
    count = 0
    for memory_id in ids:
        cursor = conn.execute(
            """UPDATE memories
               SET use_count=use_count+1, last_used_at=?, updated_at=updated_at
               WHERE id=?""",
            (now, memory_id),
        )
        count += cursor.rowcount
    conn.commit()
    return count


def pin(conn: sqlite3.Connection, memory_id: int, pinned: bool = True) -> bool:
    cursor = conn.execute(
        "UPDATE memories SET pinned=?, updated_at=? WHERE id=?",
        (1 if pinned else 0, now_iso(), memory_id),
    )
    conn.commit()
    return cursor.rowcount > 0


def archive(conn: sqlite3.Connection, memory_id: int) -> bool:
    cursor = conn.execute(
        "UPDATE memories SET status='archived', updated_at=? WHERE id=?",
        (now_iso(), memory_id),
    )
    conn.commit()
    return cursor.rowcount > 0


def promote(conn: sqlite3.Connection) -> int:
    """候选自动晋升：2 个以上来源印证，或被实际使用 3 次。"""
    rows = conn.execute(
        "SELECT id, sources, source_agent, use_count FROM memories WHERE status='candidate'"
    ).fetchall()
    promoted = 0
    for row in rows:
        sources = set(_split_sources(row["sources"] or row["source_agent"]))
        if len(sources) >= 2 or (row["use_count"] or 0) >= 3:
            conn.execute(
                "UPDATE memories SET status='confirmed', updated_at=? WHERE id=?",
                (now_iso(), row["id"]),
            )
            promoted += 1
    conn.commit()
    return promoted


def decay(conn: sqlite3.Connection, days: int = 180) -> int:
    """长期未用、非置顶的候选退到 archive（不物理删除）。"""
    cutoff = (datetime.now() - timedelta(days=days)).isoformat(timespec="seconds")
    cursor = conn.execute(
        """UPDATE memories SET status='archived', updated_at=?
           WHERE status='candidate' AND pinned=0
             AND COALESCE(last_used_at, updated_at) < ?""",
        (now_iso(), cutoff),
    )
    conn.commit()
    return cursor.rowcount


def get(conn: sqlite3.Connection, memory_id: int) -> dict | None:
    row = conn.execute("SELECT * FROM memories WHERE id=?", (memory_id,)).fetchone()
    return dict(row) if row else None


def stats(conn: sqlite3.Connection) -> dict:
    def one(sql: str, params: tuple = ()) -> int:
        row = conn.execute(sql, params).fetchone()
        return int(row[0]) if row and row[0] is not None else 0

    by_status = {row["status"]: row["n"] for row in conn.execute(
        "SELECT status, COUNT(*) AS n FROM memories GROUP BY status")}
    by_kind = {row["kind"]: row["n"] for row in conn.execute(
        "SELECT kind, COUNT(*) AS n FROM memories GROUP BY kind ORDER BY n DESC")}
    by_source: dict[str, int] = {}
    for row in conn.execute("SELECT sources, source_agent FROM memories"):
        for source in set(_split_sources(row["sources"] or row["source_agent"])):
            by_source[source] = by_source.get(source, 0) + 1
    last_harvest = conn.execute(
        "SELECT ts, source FROM harvest_runs ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "total": one("SELECT COUNT(*) FROM memories"),
        "confirmed": by_status.get("confirmed", 0),
        "candidate": by_status.get("candidate", 0),
        "superseded": by_status.get("superseded", 0),
        "archived": by_status.get("archived", 0),
        "pinned": one("SELECT COUNT(*) FROM memories WHERE pinned=1"),
        "by_status": by_status,
        "by_kind": by_kind,
        "by_source": by_source,
        "last_harvest": dict(last_harvest) if last_harvest else None,
        "recalls": one("SELECT COUNT(*) FROM retrieval_log"),
        "db_bytes": conn.execute("PRAGMA page_count").fetchone()[0]
        * conn.execute("PRAGMA page_size").fetchone()[0],
    }
