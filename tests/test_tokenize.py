import unittest

from memrouter import tokenize as tk


class TokenizeTest(unittest.TestCase):
    def test_cjk_bigrams(self):
        self.assertEqual(tk.tokens("结算规则"), ["结算", "算规", "规则"])

    def test_mixed_ascii_and_cjk(self):
        toks = tk.tokens("检索SQL引擎")
        self.assertIn("sql", toks)
        self.assertIn("引擎", toks)

    def test_search_text_space_separated(self):
        blob = tk.search_text("共享记忆 检索")
        self.assertIn("共享", blob)
        self.assertTrue(blob.count(" ") >= 2)

    def test_normalize_ignores_spaces_and_punctuation(self):
        self.assertEqual(tk.norm_hash("用户 偏好：中文"), tk.norm_hash("用户偏好 中文"))

    def test_similarity_high_for_same_text(self):
        self.assertGreater(tk.similarity("结算规则：按数量乘单价", "结算规则：按数量乘单价"), 0.99)
        self.assertLess(tk.similarity("结算规则：按数量乘单价", "界面主题配色"), 0.2)

    def test_fts_query_quotes_tokens(self):
        self.assertEqual(tk.fts_query("结算 规则"), '"结算" AND "规则"')

    def test_empty(self):
        self.assertEqual(tk.tokens(""), [])
        self.assertEqual(tk.fts_query("!!!"), "")


if __name__ == "__main__":
    unittest.main()
