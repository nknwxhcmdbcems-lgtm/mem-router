"""mem 命令行入口。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

if __package__ in (None, ""):  # 直接 python cli.py 时也能跑
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    __package__ = "memrouter"

from . import config, db, harvest, inject, recall, store, sync  # noqa: E402

TASK_NAME = "MemRouter-Daily"


def _out(text: str = "") -> None:
    print(text)


def _json(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _connect(auto_init: bool = True):
    config.ensure_dirs()
    exists = config.DB_PATH.exists()
    conn = db.connect(config.DB_PATH)
    if auto_init and not exists:
        db.init_db(conn)
    return conn


def cmd_init(args) -> int:
    conn = _connect(auto_init=True)
    db.init_db(conn)
    _out(f"记忆库已就绪：{config.DB_PATH}")
    conn.close()
    return 0


def cmd_add(args) -> int:
    text = args.text
    if text == "-":
        text = sys.stdin.read()
    conn = _connect()
    result = store.add(
        conn, text, kind=args.kind, scope=args.scope, project=args.project,
        mkey=args.key, status=args.status, confidence=args.confidence,
        source_agent=args.source_agent, source_ref=args.source_ref,
        source_date=args.source_date, pinned=args.pinned,
    )
    conn.close()
    if args.json:
        _json({"id": result.id, "action": result.action})
    elif result.action == "added":
        _out(f"已写入 #{result.id}")
    elif result.action in {"duplicate", "near_duplicate"}:
        _out(f"已存在，合并来源（#{result.id}，{result.action}）")
    else:
        _out(f"未写入：{result.action}")
    return 0 if result.id else 1


def cmd_set(args) -> int:
    conn = _connect()
    result = store.set_key(conn, args.key, args.value, kind=args.kind,
                           scope=args.scope, source_agent=args.source_agent)
    conn.close()
    _out(f"{result.action} #{result.id}" if result.id else f"未写入：{result.action}")
    return 0 if result.id else 1


def cmd_recall(args) -> int:
    conn = _connect()
    stats = store.stats(conn)
    results = recall.search(conn, args.query, k=args.k, project=args.project,
                            include_archived=args.all, agent=args.agent)
    conn.close()
    if args.json:
        _json({"query": args.query, "results": results})
    else:
        _out(recall.format_results(results, args.query, stats["total"], args.project))
    return 0


def cmd_hot(args) -> int:
    conn = _connect()
    budget = args.budget or config.load_config()["hot_budget"]
    items = recall.hot_items(conn, budget_chars=budget)
    stats = store.stats(conn)
    if args.json:
        _json({"budget": budget, "items": items, "total": stats["total"]})
    else:
        _out(f"mem hot · 库 {stats['total']} 条 · 预算 {budget} 字符")
        for item in items:
            _out(f"- {item['text']}")
    conn.close()
    return 0


def _targets_for(agent: str) -> list[dict]:
    targets = config.load_config()["inject_targets"]
    if agent == "all":
        return targets
    return [t for t in targets if t["agent"] == agent]


def cmd_inject(args) -> int:
    conn = _connect()
    agent = "all" if getattr(args, "all", False) else args.agent
    targets = _targets_for(agent)
    if not targets:
        _out(f"未知 agent：{args.agent}")
        return 1
    results = inject.apply_all(conn, targets=targets, dry_run=args.dry_run)
    conn.close()
    if args.json:
        _json(results)
    else:
        for item in results:
            if item.get("error"):
                _out(f"[失败] {item['agent']}: {item['error']}")
            else:
                state = "写入" if item["changed"] else "未变"
                suffix = "（预览）" if args.dry_run else ""
                _out(f"[{state}] {item['agent']} -> {item['path']}{suffix}")
    return 0 if all(not item.get("error") for item in results) else 1


def cmd_harvest(args) -> int:
    conn = _connect()
    sources = None
    if args.source != "all":
        sources = [part.strip() for part in args.source.split(",") if part.strip()]
    result = harvest.run(conn, sources=sources)
    conn.close()
    if args.json:
        _json(result)
    else:
        for source, detail in result["sources"].items():
            _out(f"{source}: 读取 {detail['items']} 条 · 新增 {detail['added']} · "
                 f"重复 {detail['duplicates']} · 跳过 {detail['skipped']}")
        _out(f"合计：新增 {result['added']}，自动晋升 {result['promoted']}，"
             f"跳过 {result['skipped']}")
    return 0


def cmd_sync(args) -> int:
    conn = _connect()
    result = sync.sync(conn)
    conn.close()
    if args.json:
        _json(result)
    else:
        _out(f"Obsidian 镜像：{result['overview']}（{result['files']} 个文件，"
             f"{result['total']} 条记忆）")
        entry = result.get("entry") or {}
        if entry.get("error"):
            _out(f"入口页未更新：{entry['error']}")
        else:
            _out(f"入口页：{'已更新' if entry.get('changed') else '未变'}")
    return 0


def cmd_stats(args) -> int:
    conn = _connect()
    stats = store.stats(conn)
    conn.close()
    if args.json:
        _json(stats)
    else:
        _out(f"总数 {stats['total']} · 确认 {stats['confirmed']} · 候选 {stats['candidate']} "
             f"· 归档 {stats['archived']} · 旧版 {stats['superseded']} · 置顶 {stats['pinned']}")
        _out(f"最近采集：{stats['last_harvest'] or '未采集'}")
        _out("按来源：" + "，".join(f"{k}={v}" for k, v in
                                  sorted(stats["by_source"].items(), key=lambda kv: -kv[1])))
        _out("按类型：" + "，".join(f"{k}={v}" for k, v in stats["by_kind"].items()))
    return 0


def cmd_doctor(args) -> int:
    conn = _connect()
    stats = store.stats(conn)
    report = inject.doctor(conn)
    conn.close()
    problems = []
    if stats["total"] == 0:
        problems.append("库为空，先跑 mem harvest")
    last = stats.get("last_harvest")
    if not last:
        problems.append("从未采集")
    else:
        from datetime import datetime
        try:
            age_hours = (datetime.now() - datetime.fromisoformat(last["ts"])).total_seconds() / 3600
            if age_hours > 48:
                problems.append(f"最近采集已是 {age_hours:.1f} 小时前，建议 mem harvest")
        except (ValueError, TypeError):
            problems.append("采集时间无法解析")
    for item in report:
        if not item["ok"]:
            problems.append(f"{item['agent']} 注入块异常：{item['reason']}")
    if args.json:
        _json({"stats": stats, "inject": report, "problems": problems})
    else:
        _out(f"库：{stats['total']} 条；最近采集：{(last or {}).get('ts', '未采集')}")
        for item in report:
            mark = "OK" if item["ok"] else "异常"
            _out(f"[{mark}] {item['agent']}: {item['path']} "
                 f"markers={item['markers']} {item['reason']}")
        if problems:
            _out("问题：")
            for problem in problems:
                _out(f"- {problem}")
        else:
            _out("体检通过。")
    return 0 if not problems else 1


def cmd_pin(args) -> int:
    conn = _connect()
    ok = store.pin(conn, args.id, pinned=True)
    conn.close()
    _out("已置顶" if ok else "未找到")
    return 0 if ok else 1


def cmd_unpin(args) -> int:
    conn = _connect()
    ok = store.pin(conn, args.id, pinned=False)
    conn.close()
    _out("已取消置顶" if ok else "未找到")
    return 0 if ok else 1


def cmd_forget(args) -> int:
    conn = _connect()
    ok = store.archive(conn, args.id)
    conn.close()
    _out("已归档" if ok else "未找到")
    return 0 if ok else 1


def cmd_used(args) -> int:
    conn = _connect()
    count = store.mark_used(conn, args.ids)
    conn.close()
    _out(f"已记录使用 {count} 条")
    return 0


def cmd_promote(args) -> int:
    conn = _connect()
    count = store.promote(conn)
    conn.close()
    _out(f"自动晋升 {count} 条")
    return 0


def cmd_decay(args) -> int:
    conn = _connect()
    count = store.decay(conn, days=args.days)
    conn.close()
    _out(f"归档 {count} 条低活跃候选")
    return 0


def _run_schtasks(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(["schtasks", *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def cmd_schedule(args) -> int:
    shim = Path.home() / ".local" / "bin" / "mem.cmd"
    if args.status:
        result = _run_schtasks(["/Query", "/TN", TASK_NAME])
        _out(result.stdout or result.stderr)
        return 0 if result.returncode == 0 else 1
    if args.remove:
        result = _run_schtasks(["/Delete", "/TN", TASK_NAME, "/F"])
        _out(result.stdout or result.stderr)
        return 0 if result.returncode == 0 else 1
    if not shim.exists():
        _out(f"缺少命令入口：{shim}")
        return 1
    command = f'"{shim}" daily'
    result = _run_schtasks([
        "/Create", "/TN", TASK_NAME, "/SC", "DAILY", "/ST", args.time,
        "/TR", command, "/F",
    ])
    _out(result.stdout or result.stderr)
    if result.returncode == 0:
        _out(f"已注册计划任务 {TASK_NAME}，每天 {args.time}")
    return 0 if result.returncode == 0 else 1


def cmd_daily(args) -> int:
    conn = _connect()
    harvest_result = harvest.run(conn)
    inject_results = inject.apply_all(conn)
    sync_result = sync.sync(conn)
    stats = store.stats(conn)
    conn.close()
    _out(f"daily: 新增 {harvest_result['added']} 条，库 {stats['total']} 条；"
         f"注入 {len(inject_results)} 端；镜像 {sync_result['files']} 个文件")
    errors = [item for item in inject_results if item.get("error")]
    for item in errors:
        _out(f"[失败] {item['agent']}: {item['error']}")
    return 1 if errors else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mem", description="跨 Agent 共享记忆路由")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("init", help="初始化记忆库")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("add", help="写入一条记忆")
    p.add_argument("--text", required=True, help="正文；传 - 从 stdin 读")
    p.add_argument("--kind", default="fact",
                   choices=["pref", "rule", "fact", "decision", "state", "lesson",
                            "procedure", "entity"])
    p.add_argument("--scope", default="global",
                   choices=["global", "project", "agent", "code", "tool"])
    p.add_argument("--project", default=None)
    p.add_argument("--key", default=None, help="稳定键，同键覆盖旧条")
    p.add_argument("--status", default="confirmed", choices=["confirmed", "candidate"])
    p.add_argument("--confidence", type=float, default=0.9)
    p.add_argument("--source-agent", default="user")
    p.add_argument("--source-ref", default="manual")
    p.add_argument("--source-date", default=None)
    p.add_argument("--pinned", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_add)

    p = sub.add_parser("set", help="按 key 覆盖写入")
    p.add_argument("key")
    p.add_argument("value")
    p.add_argument("--kind", default="pref")
    p.add_argument("--scope", default="global")
    p.add_argument("--source-agent", default="user")
    p.set_defaults(func=cmd_set)

    p = sub.add_parser("recall", help="检索记忆")
    p.add_argument("query")
    p.add_argument("--k", type=int, default=8)
    p.add_argument("--project", default=None)
    p.add_argument("--agent", default=None, help="记录调用方 agent 名")
    p.add_argument("--all", action="store_true", help="包含归档")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_recall)

    p = sub.add_parser("hot", help="打印常驻热记忆")
    p.add_argument("--budget", type=int, default=None)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_hot)

    p = sub.add_parser("inject", help="写入四端常驻文件")
    p.add_argument("--agent", default="all", choices=["all", "codex", "dsh", "workbuddy", "hermes"])
    p.add_argument("--all", action="store_true", help="等同于 --agent all")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_inject)

    p = sub.add_parser("harvest", help="采集各 agent 原生记忆")
    p.add_argument("--source", default="all")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_harvest)

    p = sub.add_parser("sync", help="生成 Obsidian 镜像")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("stats", help="库统计")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_stats)

    p = sub.add_parser("doctor", help="体检")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_doctor)

    for name, func, help_text in (
        ("pin", cmd_pin, "置顶"), ("unpin", cmd_unpin, "取消置顶"),
        ("forget", cmd_forget, "归档"),
    ):
        p = sub.add_parser(name, help=help_text)
        p.add_argument("id", type=int)
        p.set_defaults(func=func)

    p = sub.add_parser("used", help="记录实际使用")
    p.add_argument("ids", type=int, nargs="+")
    p.set_defaults(func=cmd_used)

    p = sub.add_parser("promote", help="自动晋升候选")
    p.set_defaults(func=cmd_promote)

    p = sub.add_parser("decay", help="归档长期未用候选")
    p.add_argument("--days", type=int, default=180)
    p.set_defaults(func=cmd_decay)

    p = sub.add_parser("sync-mirror", help=argparse.SUPPRESS)
    p.set_defaults(func=cmd_sync)

    p = sub.add_parser("daily", help="采集 + 注入 + 镜像（计划任务用）")
    p.set_defaults(func=cmd_daily)

    p = sub.add_parser("schedule", help="Windows 计划任务")
    p.add_argument("--status", action="store_true")
    p.add_argument("--remove", action="store_true")
    p.add_argument("--time", default="08:35")
    p.set_defaults(func=cmd_schedule)

    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except KeyboardInterrupt:
        return 130
    except Exception as exc:  # 命令行边界：给出明确错误而不是堆栈
        _out(f"mem 出错：{exc}")
        if "--debug" in (argv or sys.argv):
            raise
        return 1
