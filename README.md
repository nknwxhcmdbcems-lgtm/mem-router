# MemRouter

**Zero-dependency, local-first cross-agent memory router.**

English | [简体中文](README.zh-CN.md)

[![CI](https://github.com/nknwxhcmdbcems-lgtm/mem-router/actions/workflows/ci.yml/badge.svg)](https://github.com/nknwxhcmdbcems-lgtm/mem-router/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Dependencies: Zero](https://img.shields.io/badge/dependencies-zero%20(stdlib%20only)-brightgreen.svg)](#)

MemRouter unifies persistent memory across multiple AI coding and productivity agents—such as **OpenAI Codex**, **Claude Code**, **Cursor**, **Hermes**, **DeepSeek Harness (DSH)**, **WorkBuddy**, and **Obsidian**—using a single local SQLite FTS5 database, a lightweight `mem` CLI, and safe marker-bounded injection into each agent's native instruction files.

It does **not** replace any agent's native memory system. Instead, it harvests, deduplicates, ranks, and routes confirmed preferences, decisions, rules, and project context so every agent stays in sync.

---

## Why MemRouter?

Developers increasingly switch between multiple agents (Codex in the terminal, desktop agents, IDE assistants, Obsidian notes), causing preferences and project decisions to fragment across silos.

| Problem with Siloed Agent Memory | How MemRouter Solves It |
| --- | --- |
| Agents forget to read external memory folders | Injects a compact, marker-bounded hot-memory block into each agent's always-loaded `AGENTS.md` / `MEMORY.md` |
| Memory only updates when manually asked | Automated harvesting from native memory files; entries corroborated by 2+ agents auto-promote to `confirmed` |
| Poor CJK + mixed-language search in naive grep | Built-in SQLite FTS5 with CJK bigram + ASCII tokenization and near-duplicate collapsing |
| Risk of leaking secrets or corrupting config files | Regex secret-rejection gate (`sk-`, `ghp_`, `xox*`, etc.) + automatic timestamped backups before every file edit |
| Heavy runtime footprint (vector DBs, Docker, servers) | Pure Python standard library (`sqlite3` + `unittest`), zero external dependencies, runs locally in milliseconds |

---

## Architecture

```text
Harvest (scheduled daily or on-demand)
  ├── Codex       ~/.codex/memories/{MEMORY,memory_summary}.md
  ├── Claude Code $CLAUDE_HOME/CLAUDE.md & projects/*/memory/*.md
  ├── Cursor      $CURSOR_HOME/rules/*.{mdc,md} & .cursorrules
  ├── Hermes      $HERMES_HOME/memories/{MEMORY,USER}.md & memory.db (read-only)
  ├── WorkBuddy   ~/.workbuddy-ai/{MEMORY,USER}.md
  └── Obsidian    $MEM_ROUTER_VAULT/AI共享记忆/*.md
          │
          ▼
  ~/.agent-memory/mem.db  (SQLite WAL + FTS5)
  Atomic entries · CJK bigram search · Source merging · Key superseding · Auto-promotion
          │
     ┌────┴────────────────┐
     ▼                     ▼
  mem inject            mem recall / mem add
  Marker-bounded        On-demand CLI retrieval & write-back
  AGENTS.md / MEMORY.md from any agent's shell
          │
          ▼
  Read-only Obsidian Mirror ($MEM_ROUTER_VAULT/AI共享记忆/记忆库/)
```

---

## Quick Start

### 1. Install (Zero Dependencies)

Requires **Python 3.10+**.

```bash
git clone https://github.com/nknwxhcmdbcems-lgtm/mem-router.git
cd mem-router

# Option A: Install editable CLI (`mem`)
pip install -e .

# Option B: Run directly without installing
python run.py --help
```

### 2. Common Commands

```bash
# Search shared memory across all agents
mem recall "deployment rules" --k 8

# Add a new confirmed decision or preference
mem add --kind decision --text "Always run unit tests before creating a release tag"

# Supersede an existing fact using a stable key (old entry is marked superseded)
mem add --kind pref --key pref.language --text "Default response language: English"

# Pin a high-priority entry or record usage feedback
mem pin <id>
mem used <id>

# Harvest from configured agent sources, inject hot blocks, and sync Obsidian mirror
mem harvest
mem inject --all
mem sync

# Inspect database stats and verify marker integrity across agents
mem stats
mem doctor
```

Supported memory `--kind` values:
`pref` | `rule` | `fact` | `decision` | `state` | `lesson` | `procedure` | `entity`

---

## Supported Agent Targets

MemRouter only modifies text strictly inside `<!-- MEMROUTER:START --> ... <!-- MEMROUTER:END -->` markers and saves a backup in `~/.agent-memory/backups/` (keeping the last 10 snapshots per file) before every write.

| Agent | Default File | Injection Mode |
| --- | --- | --- |
| **Codex** | `~/.codex/AGENTS.md` | Append full hot-memory block (~1,400 chars) |
| **Claude Code** | `$CLAUDE_HOME/CLAUDE.md` | Append full hot-memory block (~1,400 chars) |
| **Cursor** | `$CURSOR_HOME/rules/mem-router.mdc` | Append full hot-memory block (~1,400 chars) |
| **DeepSeek Harness (DSH)** | `~/.dsh/AGENTS.md` | Prepend full hot-memory block (~1,400 chars) |
| **WorkBuddy** | `~/.workbuddy-ai/MEMORY.md` | Prepend full hot-memory block (~1,200 chars) |
| **Hermes** | `$HERMES_HOME/memories/MEMORY.md` | Append compact pointer block (~260 chars, respects 2,201-char cap) |

---

## Configuration

All default paths can be overridden via environment variables or `~/.agent-memory/config.json`:

| Environment Variable | Default | Purpose |
| --- | --- | --- |
| `MEM_ROUTER_HOME` | `~/.agent-memory` | Directory for `mem.db`, `backups/`, `logs/`, and `config.json` |
| `MEM_ROUTER_VAULT` | `~/Documents/Obsidian` | Obsidian vault root for harvesting & read-only mirror sync |
| `HERMES_HOME` | `~/.hermes` | Hermes home directory |
| `CLAUDE_HOME` | `~/.claude` | Claude Code config & project memories directory |
| `CURSOR_HOME` | `~/.cursor` | Cursor rules directory |

---

## Scheduling (Windows Task Scheduler)

```powershell
mem schedule --time 08:35
mem schedule --status
mem schedule --remove
```

---

## Development & Testing

MemRouter uses Python's built-in `unittest` framework—no extra test dependencies required:

```bash
python -m unittest discover -s tests -t . -v
```

---

## Safety & Rollback

- **Secret filtering**: Entries matching API key or token patterns (`sk-*`, `ghp_*`, `xox*`, `api_key=...`) are automatically rejected at both `add` and `harvest` time.
- **Safe rollback**: Copy any timestamped `.bak` file from `~/.agent-memory/backups/` back over the target file and run `mem doctor` to verify.

---

## License

[MIT](LICENSE)
