import tempfile
import unittest
from pathlib import Path

from memrouter import db, recall, store


class RecallTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = db.connect(Path(self.tmp.name) / "mem.db")
        db.init_db(self.conn)
        store.add(self.conn, "默认用中文回复，结论优先", kind="pref", status="confirmed",
                  pinned=True, source_agent="hermes")
        store.add(self.conn, "测试环境的模拟订单一律剔除", kind="rule", status="confirmed",
                  scope="project", project="订单系统", source_agent="hermes")
        store.add(self.conn, "官方文档优先于第三方博客", kind="fact", status="confirmed",
                  scope="project", project="检索服务", source_agent="codex")
        store.add(self.conn, "示例小程序使用浅色主题", kind="fact", status="candidate",
                  source_agent="dsh")

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_search_hits_expected(self):
        results = recall.search(self.conn, "模拟订单 剔除")
        self.assertTrue(results)
        self.assertIn("模拟订单", results[0]["text"])

    def test_project_filter_excludes_other_project(self):
        results = recall.search(self.conn, "官方", project="订单系统")
        texts = [r["text"] for r in results]
        self.assertFalse(any("文档" in t for t in texts))

    def test_candidate_is_searchable(self):
        results = recall.search(self.conn, "小程序 主题")
        self.assertTrue(any(r["status"] == "candidate" for r in results))

    def test_log_written(self):
        recall.search(self.conn, "剔除", agent="dsh")
        count = self.conn.execute("SELECT COUNT(*) FROM retrieval_log").fetchone()[0]
        self.assertEqual(count, 1)

    def test_format_has_source_and_date(self):
        results = recall.search(self.conn, "模拟订单")
        text = recall.format_results(results, "模拟订单", total=4)
        self.assertIn("hermes", text)
        self.assertIn("命中", text)

    def test_hot_prefers_pinned_and_respects_budget(self):
        items = recall.hot_items(self.conn, budget_chars=120)
        self.assertEqual(items[0]["text"], "默认用中文回复，结论优先")
        self.assertLessEqual(sum(len(i["text"]) + 8 for i in items), 120)

    def test_hot_only_includes_flagged_items(self):
        store.add(self.conn, "本周先做日志归档", kind="state", status="confirmed", hot=True)
        store.add(self.conn, "普通事实不该常驻", kind="fact", status="confirmed")
        texts = [i["text"] for i in recall.hot_items(self.conn, budget_chars=600)]
        self.assertIn("本周先做日志归档", texts)
        self.assertNotIn("普通事实不该常驻", texts)

    def test_no_results_message(self):
        self.assertEqual(recall.search(self.conn, "完全不存在的东西"), [])
        text = recall.format_results([], "完全不存在的东西", total=4)
        self.assertIn("没有命中", text)

    def test_variants_are_grouped_in_output(self):
        store.add(self.conn, "测试环境的模拟订单一律剔除，报表统计全剔，结算=数量×单价",
                  kind="rule", status="confirmed", source_agent="hermes")
        store.add(self.conn, "测试环境中的模拟订单一律剔除；结算金额=数量×单价汇总",
                  kind="rule", status="confirmed", source_agent="workbuddy")
        results = recall.search(self.conn, "模拟订单 剔除")
        text = recall.format_results(results, "模拟订单 剔除", total=10)
        self.assertIn("同主题", text)
        self.assertEqual(text.count("模拟订单"), 1)  # 只展示一条主条目


if __name__ == "__main__":
    unittest.main()
