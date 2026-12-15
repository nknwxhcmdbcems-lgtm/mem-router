# MemRouter v1 规格（已确认）

## Goal
在本机建立一个跨 Codex / DSH / Hermes / WorkBuddy 的本地共享记忆路由：单一 SQLite 记忆库 +
一条 `mem` 命令 + 四端常驻文件受控注入 + 每日自动采集，使任一 agent 能检索到其他 agent
已确认的偏好、决策、业务口径与项目状态。

## Scope
- 代码：`<repo-root>`（Python 3.10+ 标准库，零第三方依赖）。
- 数据：`~/.agent-memory/`（`mem.db`、`backups/`、`logs/`）。
- 采集源：
  - `$HERMES_HOME/memories/{MEMORY,USER}.md`
  - `$MEM_ROUTER_VAULT/Hermes记忆/*.md`
  - `$HERMES_HOME/memory_system/data/memory.db`（只读）
  - `~/.codex/memories/{memory_summary,MEMORY}.md`
  - `~/.workbuddy-ai/{MEMORY,USER}.md`
  - `$MEM_ROUTER_VAULT/AI共享记忆`
- 注入点：
  - `~/.codex/AGENTS.md`
  - `~/.dsh/AGENTS.md`
  - `~/.workbuddy-ai/MEMORY.md`
  - `$HERMES_HOME/memories/MEMORY.md`（仅指针，因 Hermes 有 2201 字符上限）
- 只改受控 marker 块，写入前自动备份；Obsidian 只新增 `AI共享记忆/记忆库/` 并在入口页加 marker 块。
- Codex 采集粒度：`memory_summary.md` 全收；`MEMORY.md` 只收每个 Task Group 的
  User preferences / Reusable knowledge / Failures，并按 `applies_to: cwd=` 归项目。
- 计划任务：`MemRouter-Daily`，每天 08:35 跑 `mem daily`（采集 → 注入 → 镜像）。
- Skill：`~/.agents/skills/mem-router` 与 `$HERMES_HOME/skills/mem-router`。

## Acceptance criteria
1. `python -m unittest discover -s tests -t .` 全绿。
2. `mem harvest` 连跑两次，第二次 `added=0`，总数不变。
3. 四个常驻文件各恰好 1 个受控块；块外内容与备份逐字一致。
4. 连跑两次 `mem inject`，文件 hash 不变。
5. `mem recall` 能命中只存在于另一个 agent 原生记忆的事实，且输出带来源与日期。
6. `mem doctor` 报告四端 marker 正常、库非空、最近采集 < 48h。
7. `schtasks /Query /TN MemRouter-Daily` 显示 Ready。
8. `$MEM_ROUTER_VAULT/AI共享记忆/记忆库/00-总览.md` 存在且可读。

## Failure modes
- 文件缺失 → 创建（注入点）或跳过（采集源），doctor 报告。
- 文件被占用 → 备份后重试一次；仍失败保留原文件并明确报错。
- marker 被改写 → doctor 报 `drift`，`mem inject` 重新写回，块外不动。
- 凭据/密钥 → 整条跳过，不入库。
- 重复 → 精确 hash 合并来源；近似（Jaccard ≥ 0.86）跳过并计数。
- key 冲突 → 旧条 `superseded`，新条 `supersedes` 指向旧条。
- 库锁/损坏 → 只读打开或从备份恢复，恢复前另存现场。
- `schtasks` 被拒 → 保留手动命令并报告。
- 编码/时区 → UTF-8 无 BOM；时间按本机时区。

## Priorities
稳定性与可验证性 > 覆盖面；零依赖、低资源 > 功能丰富；先跑通“采集 → 检索 → 注入”闭环，
向量检索/MCP 下一轮；关键路径失败显式报错；自动化优先，但删除/覆盖/对外动作保持保守。

## Non-goals
不做 MCP server、向量库、常驻服务、GUI 看板；不改 Hermes `memory_system` 代码/库；不改四端
原生记忆正文（只动 marker 块）；不采集 DSH 二进制会话；不存密码/Token/身份证；不自动对外发送、
改价、改库存；不迁移/删除现有 Obsidian 笔记；不做跨设备同步。
