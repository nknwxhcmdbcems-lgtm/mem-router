"""中文友好的分词：CJK 二元组 + ASCII 词。

用法：
- tokens(text)  -> 检索 token 列表
- search_text(t) -> 写入 FTS 的空格分隔串
- normalize(t) / norm_hash(t) -> 精确去重
- similarity(a,b) -> 近似重复判断（token 集合 Jaccard）
"""
from __future__ import annotations

import hashlib
import re
import unicodedata

# 基本区 + 扩展 A + 兼容区；日文假名也按 CJK 处理（本机偶尔混日文）
CJK_CLASS = r"\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\u3040-\u30ff"
TOKEN_RE = re.compile(rf"([{CJK_CLASS}]+)|([a-z0-9][a-z0-9_.\-/]*)")


def _cjk_bigrams(run: str) -> list[str]:
    if len(run) == 1:
        return [run]
    return [run[i : i + 2] for i in range(len(run) - 1)]


def tokens(text: str) -> list[str]:
    """返回去重且保序的 token 列表。"""
    if not text:
        return []
    lowered = unicodedata.normalize("NFKC", text).lower()
    out: list[str] = []
    for match in TOKEN_RE.finditer(lowered):
        if match.group(1):
            out.extend(_cjk_bigrams(match.group(1)))
        else:
            word = match.group(2)
            if len(word) >= 2:
                out.append(word)
    seen: set[str] = set()
    unique: list[str] = []
    for token in out:
        if token not in seen:
            seen.add(token)
            unique.append(token)
    return unique


def search_text(text: str) -> str:
    return " ".join(tokens(text))


def normalize(text: str) -> str:
    """用于精确去重：NFKC、小写、去掉所有非字母数字/CJK 字符。"""
    value = unicodedata.normalize("NFKC", text or "").lower()
    value = re.sub(r"[^\w\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]+", "", value)
    return value


def norm_hash(text: str) -> str:
    return hashlib.sha1(normalize(text).encode("utf-8")).hexdigest()


def similarity(left: str, right: str) -> float:
    a = set(tokens(left))
    b = set(tokens(right))
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def fts_query(text: str, max_tokens: int = 8, operator: str = "AND") -> str:
    """构造 FTS5 MATCH 表达式；每个 token 加引号并转义。"""
    toks = tokens(text)[:max_tokens]
    if not toks:
        return ""
    quoted = ['"' + t.replace('"', '""') + '"' for t in toks]
    return f" {operator} ".join(quoted)
