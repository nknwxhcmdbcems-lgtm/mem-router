import tempfile
import unittest
from pathlib import Path

from memrouter import db
from memrouter.harvest import codex, hermes, obsidian, workbuddy


HERMES_MEMORY = """默认用中文回复
§
测试环境的模拟订单一律剔除，报表统计全剔
§
api_key=abcdefgh12345678
§
周一 9:30 同步发布看板
"""

CODEX_SUMMARY = """v1

## User Profile

Chinese Windows user.

## User preferences

- “只要结论和依据”：give the formula, numbers, and judgment directly.
- After a clear direction, complete autonomously.

## General Tips

- Chinese Windows: use PowerShell and explicit UTF-8.
"""

CODEX_MEMORY = """# Task Group: 订单对账脚本

scope: Use for reconciliation.
applies_to: cwd=C:\\Users\\demo\\Projects\\order-recon; reuse_rule=Reuse the method.

## Task 1: 对账，completed

### rollout_summary_files

- rollout_summaries/x.md

## User preferences

- For reconciliation, “测试环境的模拟订单一律剔除” is a hard rule.

## Reusable knowledge

- 结算金额 = 数量 × 单价。

## Failures and how to do differently

- Symptom: counted test orders -> fix: filter them before aggregation.
"""

WORKBUDDY_MEMORY = """# 用户长期记忆

## 指令（必须遵循）

- 全程用中文回复。
- 高风险操作必须先征得确认。

## 身份

- 姓名：示例开发者
- 所在地：深圳

## 指标口径速查

- 成交额：GMV = 单价 × 销量。
- 费率 = 补贴金额 / GMV。
"""

OBSIDIAN_FACT = """---
title: 已确认共享事实
---

# 已确认共享事实

## 沟通与判断

- 默认使用中文，表达自然、直接。
- 不虚构事实、数据或完成状态。

## 执行边界

- 删除重要数据前必须确认。
"""

OBSIDIAN_CONTEXT = """# 电商平台项目上下文

- 当前推进：价格监控与自动化测试。
- 下一步：完成 8 月结算对账。
"""


class HarvestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_hermes_memory(self):
        path = self.root / "MEMORY.md"
        path.write_text(HERMES_MEMORY, encoding="utf-8")
        items = hermes.parse_memory_file(path)
        self.assertEqual(len(items), 3)  # secret entry skipped
        texts = [i.text for i in items]
        self.assertIn("默认用中文回复", texts)
        self.assertTrue(all(i.source_agent == "hermes" for i in items))
        self.assertTrue(all(i.status == "confirmed" for i in items))

    def test_codex_parsers(self):
        codex_dir = self.root / "memories"
        codex_dir.mkdir()
        (codex_dir / "memory_summary.md").write_text(CODEX_SUMMARY, encoding="utf-8")
        (codex_dir / "MEMORY.md").write_text(CODEX_MEMORY, encoding="utf-8")
        items = codex.parse(codex_dir)
        texts = [i.text for i in items]
        self.assertTrue(any("只要结论和依据" in t for t in texts))
        self.assertTrue(any("结算金额" in t for t in texts))
        project_items = [i for i in items if i.scope == "project"]
        self.assertTrue(project_items)
        self.assertEqual(project_items[0].project, "order-recon")
        # 任务叙述不应入库
        self.assertFalse(any("rollout_summaries" in t for t in texts))

    def test_workbuddy_parser(self):
        wb_dir = self.root / "wb"
        wb_dir.mkdir()
        (wb_dir / "MEMORY.md").write_text(WORKBUDDY_MEMORY, encoding="utf-8")
        items = workbuddy.parse(wb_dir)
        texts = [i.text for i in items]
        self.assertTrue(any("全程用中文回复" in t for t in texts))
        self.assertTrue(any("GMV" in t for t in texts))
        self.assertTrue(all(i.source_agent == "workbuddy" for i in items))
        hot_texts = [i.text for i in items if i.hot]
        self.assertTrue(any("全程用中文回复" in t for t in hot_texts))
        self.assertFalse(any("GMV" in t for t in hot_texts))

    def test_obsidian_parser(self):
        vault = self.root / "vault"
        shared = vault / "AI共享记忆"
        (shared / "当前上下文").mkdir(parents=True)
        (shared / "01-已确认共享事实.md").write_text(OBSIDIAN_FACT, encoding="utf-8")
        (shared / "当前上下文" / "2026-09-02-电商平台.md").write_text(
            OBSIDIAN_CONTEXT, encoding="utf-8")
        items = obsidian.parse(vault)
        texts = [i.text for i in items]
        self.assertTrue(any("默认使用中文" in t for t in texts))
        self.assertTrue(any("价格监控" in t for t in texts))
        self.assertFalse(any(t.startswith("title:") for t in texts))
        self.assertFalse(any(t.startswith('"') for t in texts))
        project_items = [i for i in items if i.scope == "project"]
        self.assertTrue(project_items)
        self.assertEqual(project_items[0].project, "电商平台")

    def test_harvest_is_idempotent(self):
        from memrouter.harvest import run
        codex_dir = self.root / "memories"
        codex_dir.mkdir()
        (codex_dir / "memory_summary.md").write_text(CODEX_SUMMARY, encoding="utf-8")
        (codex_dir / "MEMORY.md").write_text(CODEX_MEMORY, encoding="utf-8")
        conn = db.connect(self.root / "mem.db")
        db.init_db(conn)
        first = run(conn, sources=["codex"], overrides={"codex": codex_dir})
        second = run(conn, sources=["codex"], overrides={"codex": codex_dir})
        self.assertGreater(first["added"], 0)
        self.assertEqual(second["added"], 0)
        total = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
        self.assertEqual(total, first["added"])
        conn.close()


if __name__ == "__main__":
    unittest.main()
