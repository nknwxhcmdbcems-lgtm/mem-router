import tempfile
import unittest
from pathlib import Path

from memrouter import db, store


class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "mem.db")
        db.init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def count(self):
        return self.conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]

    def test_add_and_exact_duplicate(self):
        first = store.add(self.conn, "默认用中文回复", kind="pref",
                          status="confirmed", source_agent="hermes")
        self.assertEqual(first.action, "added")
        second = store.add(self.conn, "默认用中文回复。", kind="pref",
                           status="confirmed", source_agent="codex")
        self.assertEqual(second.action, "duplicate")
        self.assertEqual(self.count(), 1)
        row = store.get(self.conn, first.id)
        self.assertIn("codex", row["sources"])
        self.assertIn("hermes", row["sources"])

    def test_near_duplicate(self):
        first = store.add(self.conn, "测试环境的模拟订单一律剔除", kind="rule",
                          status="confirmed", source_agent="hermes")
        second = store.add(self.conn, "规则：测试环境的模拟订单一律剔除", kind="rule",
                           status="confirmed", source_agent="workbuddy")
        self.assertEqual(second.action, "near_duplicate")
        self.assertEqual(self.count(), 1)

    def test_secret_rejected(self):
        result = store.add(self.conn, "api_key=abcdefgh12345678", kind="fact")
        self.assertEqual(result.action, "secret_rejected")
        self.assertEqual(self.count(), 0)

    def test_short_text_rejected(self):
        self.assertEqual(store.add(self.conn, "好", kind="fact").action, "too_short")

    def test_key_supersede(self):
        old = store.add(self.conn, "默认语言：中文", kind="pref", mkey="pref.language",
                        status="confirmed", source_agent="user")
        new = store.set_key(self.conn, "pref.language", "默认语言：英文")
        self.assertEqual(new.action, "added")
        self.assertEqual(store.get(self.conn, old.id)["status"], "superseded")
        row = store.get(self.conn, new.id)
        self.assertEqual(row["status"], "confirmed")
        self.assertEqual(row["supersedes"], old.id)
        hits = self.conn.execute(
            "SELECT COUNT(*) FROM memories WHERE mkey='pref.language' AND status='superseded'"
        ).fetchone()[0]
        self.assertEqual(hits, 1)

    def test_promote_two_sources(self):
        first = store.add(self.conn, "结算按数量乘单价计算", kind="fact", status="candidate",
                          source_agent="hermes")
        store.add(self.conn, "结算按数量乘单价计算", kind="fact", status="candidate",
                  source_agent="codex")
        self.assertEqual(store.promote(self.conn), 1)
        self.assertEqual(store.get(self.conn, first.id)["status"], "confirmed")

    def test_mark_used_and_pin(self):
        item = store.add(self.conn, "周一 9:30 同步发布看板", kind="procedure", status="confirmed")
        self.assertTrue(store.pin(self.conn, item.id))
        self.assertEqual(store.mark_used(self.conn, [item.id]), 1)
        row = store.get(self.conn, item.id)
        self.assertEqual(row["use_count"], 1)
        self.assertEqual(row["pinned"], 1)

    def test_stats(self):
        store.add(self.conn, "默认用中文回复", kind="pref", status="confirmed", source_agent="hermes")
        store.add(self.conn, "结算按数量乘单价计算", kind="fact", status="candidate", source_agent="codex")
        stats = store.stats(self.conn)
        self.assertEqual(stats["total"], 2)
        self.assertEqual(stats["confirmed"], 1)
        self.assertEqual(stats["candidate"], 1)
        self.assertEqual(stats["by_source"]["hermes"], 1)


if __name__ == "__main__":
    unittest.main()
