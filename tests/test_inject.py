import tempfile
import unittest
from pathlib import Path

from memrouter import db, inject, store


class InjectTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.conn = db.connect(self.root / "mem.db")
        db.init_db(self.conn)
        store.add(self.conn, "默认用中文回复", kind="pref", status="confirmed", pinned=True)
        self.target = self.root / "AGENTS.md"
        self.target.write_text("# 原有内容\n\n规则 A 必须保留。\n", encoding="utf-8")
        self.block = inject.build_block(self.conn, agent="codex", budget=1200)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_block_contains_rules(self):
        self.assertIn("共享记忆路由", self.block)
        self.assertIn("mem recall", self.block)
        self.assertIn("默认用中文回复", self.block)

    def test_prepend_keeps_original(self):
        result = inject.apply_block(self.target, self.block, mode="prepend",
                                    backup_dir=self.root / "bak")
        text = self.target.read_text(encoding="utf-8")
        self.assertEqual(inject.count_blocks(text), 1)
        self.assertIn("规则 A 必须保留。", text)
        self.assertTrue(result["changed"])

    def test_apply_is_idempotent(self):
        inject.apply_block(self.target, self.block, mode="prepend", backup_dir=self.root / "bak")
        first = self.target.read_text(encoding="utf-8")
        result = inject.apply_block(self.target, self.block, mode="prepend",
                                    backup_dir=self.root / "bak")
        second = self.target.read_text(encoding="utf-8")
        self.assertEqual(first, second)
        self.assertFalse(result["changed"])

    def test_replaces_old_block(self):
        inject.apply_block(self.target, self.block, mode="prepend", backup_dir=self.root / "bak")
        store.add(self.conn, "新增置顶规则", kind="rule", status="confirmed", pinned=True)
        new_block = inject.build_block(self.conn, agent="codex", budget=1200)
        inject.apply_block(self.target, new_block, mode="prepend", backup_dir=self.root / "bak")
        text = self.target.read_text(encoding="utf-8")
        self.assertEqual(inject.count_blocks(text), 1)
        self.assertIn("新增置顶规则", text)
        self.assertIn("规则 A 必须保留。", text)
        self.assertEqual(text.count(inject.MARK_END), 1)

    def test_append_mode(self):
        inject.apply_block(self.target, self.block, mode="append", backup_dir=self.root / "bak")
        text = self.target.read_text(encoding="utf-8")
        self.assertTrue(text.startswith("# 原有内容"))

    def test_creates_missing_file(self):
        missing = self.root / "sub" / "AGENTS.md"
        inject.apply_block(missing, self.block, mode="prepend", backup_dir=self.root / "bak")
        self.assertTrue(missing.exists())
        self.assertEqual(inject.count_blocks(missing.read_text(encoding="utf-8")), 1)

    def test_backup_written(self):
        inject.apply_block(self.target, self.block, mode="prepend", backup_dir=self.root / "bak")
        backups = list((self.root / "bak").glob("*.bak"))
        self.assertEqual(len(backups), 1)
        self.assertIn("规则 A 必须保留。", backups[0].read_text(encoding="utf-8"))

    def test_mismatched_markers_raise(self):
        self.target.write_text("<!-- mem-router:start -->\nonly start\n", encoding="utf-8")
        with self.assertRaises(inject.InjectError):
            inject.apply_block(self.target, self.block, mode="prepend",
                               backup_dir=self.root / "bak")

    def test_strip_block(self):
        inject.apply_block(self.target, self.block, mode="prepend", backup_dir=self.root / "bak")
        stripped = inject.strip_block(self.target.read_text(encoding="utf-8"))
        self.assertEqual(stripped.strip(), "# 原有内容\n\n规则 A 必须保留。".strip())

    def test_doctor_ok(self):
        inject.apply_block(self.target, self.block, mode="prepend", backup_dir=self.root / "bak")
        report = inject.doctor(self.conn, targets=[{
            "agent": "codex", "path": self.target, "style": "full", "budget": 1200,
            "mode": "prepend",
        }])
        self.assertEqual(len(report), 1)
        self.assertTrue(report[0]["ok"], report[0])
        self.assertEqual(report[0]["markers"], 1)

    def test_pointer_style(self):
        block = inject.build_block(self.conn, agent="hermes", budget=260, style="pointer")
        self.assertIn("mem recall", block)
        self.assertLess(len(block), 500)


if __name__ == "__main__":
    unittest.main()
