import tempfile
import unittest
from pathlib import Path

from memrouter import db, inject
from memrouter.harvest import claude_code, cursor, run


CLAUDE_MD = f"""# Global Instructions

## Preferences
- Always explain trade-offs concisely before refactoring.
- Prefer pure Python standard library when possible.

## Pitfalls
- Never commit API keys such as sk-1234567890abcdef1234.

{inject.MARK_START}
## 共享记忆路由（MemRouter 自动维护，勿手改本块）
- This injected line must NOT be harvested back.
{inject.MARK_END}
"""

CLAUDE_PROJECT_MEM = """---
name: release-discipline
description: Release rules for mem-router
type: feedback
---

- Always run full unittest suite before tagging a release.
- Keep README English and Chinese sections in sync.
"""

CURSOR_MDC = f"""---
description: Core engineering conventions
alwaysApply: true
---

## Coding Style
- Use type hints for all public Python functions.
- Keep CLI output deterministic and script-friendly.

## Avoid
- Do not silently swallow database write failures.

{inject.MARK_START}
- Injected block content should be stripped before harvesting.
{inject.MARK_END}
"""

LEGACY_CURSORRULES = """- Prefer small, focused commits with clear messages.
- api_key=abcdefgh12345678
"""


class ClaudeAndCursorHarvestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_claude_code_parses_md_and_project_memories(self):
        claude_home = self.root / ".claude"
        proj_mem = claude_home / "projects" / "C--Users-demo-mem-router" / "memory"
        proj_mem.mkdir(parents=True)
        (claude_home / "CLAUDE.md").write_text(CLAUDE_MD, encoding="utf-8")
        (proj_mem / "release.md").write_text(CLAUDE_PROJECT_MEM, encoding="utf-8")

        items = claude_code.parse(claude_home)
        texts = [i.text for i in items]

        self.assertTrue(any("explain trade-offs concisely" in t for t in texts))
        self.assertTrue(any("full unittest suite" in t for t in texts))
        # Injected block and secret lines must be excluded
        self.assertFalse(any("must NOT be harvested back" in t for t in texts))
        self.assertFalse(any("sk-1234567890" in t for t in texts))

        proj_items = [i for i in items if i.scope == "project"]
        self.assertTrue(proj_items)
        self.assertEqual(proj_items[0].project, "router")
        self.assertTrue(all(i.source_agent == "claude_code" for i in items))

    def test_cursor_parses_mdc_and_legacy_rules(self):
        cursor_home = self.root / ".cursor"
        rules_dir = cursor_home / "rules"
        rules_dir.mkdir(parents=True)
        (rules_dir / "conventions.mdc").write_text(CURSOR_MDC, encoding="utf-8")
        (cursor_home / ".cursorrules").write_text(LEGACY_CURSORRULES, encoding="utf-8")

        items = cursor.parse(cursor_home)
        texts = [i.text for i in items]

        self.assertTrue(any("type hints" in t for t in texts))
        self.assertTrue(any("small, focused commits" in t for t in texts))
        self.assertFalse(any("stripped before harvesting" in t for t in texts))
        self.assertFalse(any("api_key=" in t for t in texts))
        self.assertTrue(any(i.hot for i in items))
        self.assertTrue(all(i.source_agent == "cursor" for i in items))

    def test_claude_and_cursor_harvest_idempotent(self):
        claude_home = self.root / ".claude"
        claude_home.mkdir()
        (claude_home / "CLAUDE.md").write_text(CLAUDE_MD, encoding="utf-8")

        cursor_home = self.root / ".cursor"
        (cursor_home / "rules").mkdir(parents=True)
        (cursor_home / "rules" / "style.mdc").write_text(CURSOR_MDC, encoding="utf-8")

        conn = db.connect(self.root / "mem.db")
        db.init_db(conn)
        first = run(
            conn,
            sources=["claude_code", "cursor"],
            overrides={"claude_code": claude_home, "cursor": cursor_home},
        )
        second = run(
            conn,
            sources=["claude_code", "cursor"],
            overrides={"claude_code": claude_home, "cursor": cursor_home},
        )
        self.assertGreater(first["added"], 0)
        self.assertEqual(second["added"], 0)
        conn.close()


if __name__ == "__main__":
    unittest.main()
