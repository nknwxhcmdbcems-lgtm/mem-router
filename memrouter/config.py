"""MemRouter 配置：路径、注入目标、采集源。

所有路径都可用环境变量覆盖，方便在别的机器/隔离测试里跑。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

HOME = Path.home()

DATA_DIR = Path(os.environ.get("MEM_ROUTER_HOME", str(HOME / ".agent-memory")))
DB_PATH = DATA_DIR / "mem.db"
BACKUP_DIR = DATA_DIR / "backups"
LOG_DIR = DATA_DIR / "logs"
CONFIG_PATH = DATA_DIR / "config.json"

VAULT = Path(os.environ.get("MEM_ROUTER_VAULT", str(HOME / "Documents" / "Obsidian")))
MIRROR_DIR = VAULT / "AI共享记忆" / "记忆库"
MIRROR_ENTRY = VAULT / "AI共享记忆" / "00-入口与规则.md"

HERMES_HOME = Path(os.environ.get("HERMES_HOME", str(HOME / ".hermes")))
CLAUDE_HOME = Path(os.environ.get("CLAUDE_HOME", str(HOME / ".claude")))
CURSOR_HOME = Path(os.environ.get("CURSOR_HOME", str(HOME / ".cursor")))

HOT_BUDGET_DEFAULT = 1200

# 四端“每次会话必读”的文件。mode=prepend|append；style=full|pointer。
INJECT_TARGETS = [
    {
        "agent": "codex",
        "label": "Codex",
        "path": HOME / ".codex" / "AGENTS.md",
        "mode": "append",
        "style": "full",
        "budget": 1400,
    },
    {
        "agent": "claude_code",
        "label": "Claude Code",
        "path": CLAUDE_HOME / "CLAUDE.md",
        "mode": "append",
        "style": "full",
        "budget": 1400,
    },
    {
        "agent": "cursor",
        "label": "Cursor",
        "path": CURSOR_HOME / "rules" / "mem-router.mdc",
        "mode": "append",
        "style": "full",
        "budget": 1400,
    },
    {
        "agent": "dsh",
        "label": "DeepSeek Harness",
        "path": HOME / ".dsh" / "AGENTS.md",
        "mode": "prepend",
        "style": "full",
        "budget": 1400,
    },
    {
        "agent": "workbuddy",
        "label": "WorkBuddy",
        "path": HOME / ".workbuddy-ai" / "MEMORY.md",
        "mode": "prepend",
        "style": "full",
        "budget": 1200,
    },
    {
        # Hermes 的 MEMORY.md 有 2201 字符上限且会被它自己的 memory 工具重写，
        # 只放指针，不塞热记忆正文。
        "agent": "hermes",
        "label": "Hermes",
        "path": HERMES_HOME / "memories" / "MEMORY.md",
        "mode": "append",
        "style": "pointer",
        "budget": 260,
    },
]

HARVEST_SOURCES = [
    "hermes",       # $HERMES_HOME/memories/{MEMORY,USER}.md
    "hermes_notes",  # $MEM_ROUTER_VAULT/Hermes记忆/*.md
    "hermes_db",    # $HERMES_HOME/memory_system/data/memory.db (read-only)
    "codex",        # ~/.codex/memories/{MEMORY,memory_summary}.md
    "claude_code",  # $CLAUDE_HOME/CLAUDE.md & projects/*/memory/*.md
    "cursor",       # $CURSOR_HOME/rules/*.{mdc,md} & .cursorrules
    "workbuddy",    # ~/.workbuddy-ai/{MEMORY,USER}.md
    "obsidian",     # $MEM_ROUTER_VAULT/AI共享记忆
]

# 采集时整文件跳过的文件名（凭据/密钥/导航页）。
HARVEST_SKIP_FILES = {
    "连接与凭据.md",
    "README.md",
    "主agent记忆索引.md",
    "记忆Wiki地图.md",
}

HARVEST_FILE_CAPS = {
    # 大文件只取尾部条目，避免一次灌入几万字。
    "行业见识.md": 80,
    "EVOLUTION_LOG.md": 80,
    "业务与项目.md": 200,
    "环境与机器.md": 200,
}


def ensure_dirs() -> None:
    for d in (DATA_DIR, BACKUP_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    """读取 ~/.agent-memory/config.json 覆盖默认值。"""
    cfg = {
        "hot_budget": HOT_BUDGET_DEFAULT,
        "inject_targets": INJECT_TARGETS,
        "harvest_sources": HARVEST_SOURCES,
    }
    if CONFIG_PATH.exists():
        try:
            user = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            user = {}
        if isinstance(user.get("hot_budget"), int) and user["hot_budget"] > 200:
            cfg["hot_budget"] = user["hot_budget"]
        if isinstance(user.get("harvest_sources"), list):
            cfg["harvest_sources"] = [s for s in user["harvest_sources"] if s in HARVEST_SOURCES]
    return cfg
