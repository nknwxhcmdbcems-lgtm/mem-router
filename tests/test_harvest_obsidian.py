"""收件箱采集：按 ## 分段合并（2026-10-19 修：一篇清单式笔记炸成 16 条碎片）。"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from memrouter.harvest import obsidian


def _make_vault(root: Path, note: str) -> Path:
    vault = root / "vault"
    inbox = vault / "AI共享记忆" / "收件箱" / "Hermes"
    inbox.mkdir(parents=True)
    (inbox / "2026-10-19-测试归档.md").write_text(note, encoding="utf-8")
    return vault


def test_inbox_groups_bullets_by_section(tmp_path):
    note = (
        "# 标题\n\n"
        "## 第一节\n"
        "- 甲方内容说明\n"
        "- 乙方内容说明\n\n"
        "## 第二节\n"
        "- 丙方内容说明\n"
    )
    items = obsidian.parse(_make_vault(tmp_path, note))
    texts = [i.text for i in items]
    assert len(texts) == 2, texts
    assert texts[0].startswith("【第一节】")
    assert "甲方内容说明" in texts[0] and "乙方内容说明" in texts[0]
    assert texts[0].count("；") == 1
    assert texts[1].startswith("【第二节】")


def test_colon_lead_in_does_not_produce_double_punctuation(tmp_path):
    note = (
        "## 生成方法\n"
        "- 同一对话串行出多张，每张：\n"
        "  1. 上传参考图保一致\n"
        "  2. 填 prompt 描述卖点\n"
    )
    items = obsidian.parse(_make_vault(tmp_path, note))
    assert len(items) == 1, [i.text for i in items]
    text = items[0].text
    assert "每张：；" not in text
    assert "每张：上传参考图保一致" in text


def test_sentence_end_does_not_produce_double_punctuation(tmp_path):
    note = "## 规则\n- 第一条说完了。\n- 第二条也说完。\n"
    items = obsidian.parse(_make_vault(tmp_path, note))
    assert len(items) == 1
    assert "。；" not in items[0].text


def test_long_section_is_chunked(tmp_path):
    bullets = "\n".join(f"- 第{i}条内容" + "字" * 60 for i in range(40))
    items = obsidian.parse(_make_vault(tmp_path, f"## 长段\n{bullets}\n"))
    assert len(items) > 1, "超长段落应切块"
    assert all(len(i.text) <= 1400 for i in items)