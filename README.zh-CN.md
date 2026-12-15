# MemRouter · 跨 Agent 共享记忆路由

[English](README.md) | 简体中文

一个本地 SQLite 记忆库 + 一条 `mem` 命令 + 多端常驻文件受控注入。
纯 Python 标准库实现（**零第三方依赖**），不替代任何 Agent 的原生记忆，而是把 **Codex / Claude Code / Cursor / Hermes / DSH / WorkBuddy / Obsidian** 的记忆自动收割、去重、排序后路由给所有 Agent。

## 为什么做 MemRouter

同时使用多个 AI 编程与办公 Agent 时，个人偏好、项目决策和踩坑记录容易散落在各自目录里。MemRouter 解决三个核心卡点：

| 常见痛点 | MemRouter 的做法 |
|---|---|
| Agent 自己经常忘读外部记忆目录 | 在各端常驻文件（`AGENTS.md` / `MEMORY.md`）注入受控热记忆块，每次会话自动生效 |
| 只有手动喊“记住”才写入 | 支持定时/手动自动收割原生记忆；被 2 个以上来源印证的候选条目自动晋升为 `confirmed` |
| 中英文混排检索不准 | 内置 SQLite FTS5 + CJK 二元分词与近似重复折叠 |
| 担心误改配置或存进密钥 | 写入前自动按正则拦截密钥（`sk-`/`ghp_`/`xox*` 等），改文件前自动留存最近 10 份备份 |

## 架构

```text
采集 harvest（每日定时 + 手动）
  ├── Codex       ~/.codex/memories/{MEMORY,memory_summary}.md
  ├── Claude Code $CLAUDE_HOME/CLAUDE.md + projects/*/memory/*.md
  ├── Cursor      $CURSOR_HOME/rules/*.{mdc,md} + .cursorrules
  ├── Hermes      $HERMES_HOME/memories/{MEMORY,USER}.md + memory.db（只读）
  ├── WorkBuddy   ~/.workbuddy-ai/{MEMORY,USER}.md
  └── Obsidian    $MEM_ROUTER_VAULT/AI共享记忆
        ↓
  ~/.agent-memory/mem.db（SQLite WAL + FTS5）
  原子条目 · CJK 二元分词 · 来源合并 · key 覆盖 · 自动晋升
        ↓
  ┌─────┴──────────────┐
  ▼                    ▼
inject                 recall / add
各端 AGENTS/MEMORY     mem recall "部署规则"
受控 marker 块         mem add --kind decision ...
        ↓
  Obsidian 只读镜像 $MEM_ROUTER_VAULT/AI共享记忆/记忆库/
```

## 快速开始

需要 **Python 3.10+**，无需安装任何第三方依赖：

```bash
git clone https://github.com/nknwxhcmdbcems-lgtm/mem-router.git
cd mem-router

# 方式一：本地可编辑安装（获得 mem 命令）
pip install -e .

# 方式二：直接运行
python run.py --help
```

### 常用命令

```bash
mem recall "部署 规则" --k 8           # 跨 Agent 检索
mem add --kind decision --text "..."   # 写入确认决策
mem stats                              # 查看库统计
mem doctor                             # 检查各端注入块与新鲜度
mem harvest                            # 手动采集
mem inject --all                       # 刷新各端常驻热记忆块
mem sync                               # 生成 Obsidian 只读镜像
```

`mem add` 支持的 `--kind`：`pref | rule | fact | decision | state | lesson | procedure | entity`。
同一条事实使用 `--key <稳定键>` 可覆盖旧结论（旧条自动标为 `superseded`）；长期有效可用 `mem pin <id>`，引用反馈用 `mem used <id>`。

## 多端接入点

| Agent | 默认文件 | 注入方式 |
|---|---|---|
| Codex | `~/.codex/AGENTS.md` | 文件末尾受控块（约 1400 字符） |
| Claude Code | `$CLAUDE_HOME/CLAUDE.md` | 文件末尾受控块（约 1400 字符） |
| Cursor | `$CURSOR_HOME/rules/mem-router.mdc` | 文件末尾受控块（约 1400 字符） |
| DSH | `~/.dsh/AGENTS.md` | 文件顶部受控块（约 1400 字符） |
| WorkBuddy | `~/.workbuddy-ai/MEMORY.md` | 文件顶部受控块（约 1200 字符） |
| Hermes | `$HERMES_HOME/memories/MEMORY.md` | 末尾轻量指针块（约 260 字符，避免触发长度上限） |

## 环境变量配置

| 变量名 | 默认值 | 说明 |
|---|---|---|
| `MEM_ROUTER_HOME` | `~/.agent-memory` | 数据库、备份、日志与 `config.json` 目录 |
| `MEM_ROUTER_VAULT` | `~/Documents/Obsidian` | Obsidian 仓库根目录 |
| `HERMES_HOME` | `~/.hermes` | Hermes 主目录 |
| `CLAUDE_HOME` | `~/.claude` | Claude Code 配置与项目记忆目录 |
| `CURSOR_HOME` | `~/.cursor` | Cursor 规则目录 |

## 定时任务（Windows）

```powershell
mem schedule --time 08:35
mem schedule --status
mem schedule --remove
```

## 运行测试

```bash
python -m unittest discover -s tests -t . -v
```

## 数据与回滚

- 数据库：`~/.agent-memory/mem.db`（SQLite WAL）。
- 每次修改各端文件前都会自动备份至 `~/.agent-memory/backups/`（每个文件保留最近 10 份）。
- 回滚单个文件：将对应 `.bak` 覆盖回原路径并运行 `mem doctor` 确认。

## 许可证

[MIT](LICENSE)
