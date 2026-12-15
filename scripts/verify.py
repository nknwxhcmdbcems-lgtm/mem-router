"""验收脚本：python scripts/verify.py（对应 docs/SPEC-v1.md 的 8 条）"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from memrouter import config, db, inject, recall  # noqa: E402
from memrouter.harvest import run as harvest_run  # noqa: E402

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, bool(ok), detail))


def outside_text(text: str, mode: str) -> str:
    if mode == "prepend":
        return text[text.index(inject.MARK_END) + len(inject.MARK_END):].strip()
    return text[: text.index(inject.MARK_START)].strip()


def main() -> int:
    proc = subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."],
        cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    tail = (proc.stderr or "").strip().splitlines()
    check("1 单元测试全绿", proc.returncode == 0, tail[-1] if tail else "")

    config.ensure_dirs()
    fresh = not config.DB_PATH.exists()
    conn = db.connect(config.DB_PATH)
    if fresh:
        db.init_db(conn)

    first = harvest_run(conn)
    second = harvest_run(conn)
    check("2 采集幂等", second["added"] == 0,
          f"第一次新增 {first['added']}，第二次 {second['added']}")

    inject.apply_all(conn)
    before = {t["agent"]: hash(Path(t["path"]).read_bytes()) for t in config.INJECT_TARGETS}
    applied = inject.apply_all(conn)
    after = {t["agent"]: hash(Path(t["path"]).read_bytes()) for t in config.INJECT_TARGETS}
    check("4 注入幂等", before == after and all(not item["changed"] for item in applied))

    for target in config.INJECT_TARGETS:
        path = Path(target["path"])
        text = path.read_text(encoding="utf-8-sig")
        check(f"3 {target['agent']} 受控块唯一", inject.count_blocks(text) == 1)
        outside = outside_text(text, target["mode"])
        if not outside:
            check(f"3 {target['agent']} 新建文件", path.exists())
            continue
        backups = list(config.BACKUP_DIR.glob(f"{target['agent']}.{path.name}.*.bak"))
        backups += list(config.BACKUP_DIR.glob(path.name + ".*.bak"))
        matched = any(b.read_text(encoding="utf-8-sig").strip() == outside for b in backups)
        check(f"3 {target['agent']} 块外未改", matched)

    hits = recall.search(conn, "INTERNAL-ONLY", k=4, log=False)
    sources = {
        source
        for hit in hits
        for source in (hit["sources"] or hit["source_agent"] or "").split(",")
    }
    check("5 跨 agent 召回", bool(hits) and "codex" in sources,
          f"命中 {len(hits)} 条，来源 {sorted(sources)}")

    report = inject.doctor(conn)
    check("6 四端体检", all(item["ok"] for item in report),
          json.dumps(report, ensure_ascii=False))

    query = subprocess.run(
        ["schtasks", "/Query", "/TN", "MemRouter-Daily"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    check("7 计划任务已注册", query.returncode == 0)

    overview = config.MIRROR_DIR / "00-总览.md"
    check("8 Obsidian 镜像", overview.exists() and overview.stat().st_size > 0,
          str(overview))

    entry = config.MIRROR_ENTRY
    if entry.exists():
        entry_text = entry.read_text(encoding="utf-8-sig")
        check("8 入口页受控块", inject.count_blocks(entry_text) == 1)

    stats = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    print(f"库内 {stats} 条；数据库 {config.DB_PATH}")
    failed = 0
    for name, ok, detail in results:
        print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f"  {detail}" if detail and not ok else ""))
        failed += 0 if ok else 1
    print(f"\n{'全部通过' if failed == 0 else str(failed) + ' 项失败'}")
    conn.close()
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
