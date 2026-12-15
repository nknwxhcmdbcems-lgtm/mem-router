"""采集器公共工具：条目模型、markdown 解析、分类。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

SKIP_FILE_NAMES = {
    "连接与凭据.md",
    "README.md",
    "主agent记忆索引.md",
    "记忆Wiki地图.md",
    "睡眠引擎提案.md",
}

_SECRET_ASSIGN_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|pwd|cookie|authorization)\s*[:=]\s*\S{8,}"
)
_SECRET_VALUE_RE = re.compile(
    r"(?i)\b(sk-[a-z0-9]{12,}|ghp_[a-z0-9]{12,}|xox[baprs]-[a-z0-9-]{10,})\b"
)


@dataclass
class Item:
    text: str
    kind: str = "fact"
    scope: str = "global"
    project: str | None = None
    status: str = "confirmed"
    confidence: float = 0.8
    source_agent: str = ""
    source_ref: str = ""
    source_date: str | None = None
    mkey: str | None = None
    hot: bool = False
    extra: dict = field(default_factory=dict)


def read_text(path: Path) -> str:
    try:
        return Path(path).read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""


def strip_frontmatter(text: str) -> str:
    if not text.startswith("---"):
        return text
    end = text.find("\n---", 3)
    if end == -1:
        return text
    return text[end + 4 :]


NOISE_RE = re.compile(
    r'^(\[\[[^\]]*\]\]|"[^"]+\.(md|json|py|exe)"|来源[:：].*|<!--.*-->)$'
)
ENV_SPECIFIC_RE = re.compile(
    r"(?:[A-Za-z]:\\|~/|\.exe\b|\.json\b|localhost|127\.0\.0\.1|端口|安装目录|venv|python\.exe)"
)


def is_noise(text: str) -> bool:
    value = text.strip()
    if NOISE_RE.match(value):
        return True
    return bool(re.fullmatch(r"(?:\[\[[^\]]*\]\]\s*)+", value))


def is_env_specific(text: str) -> bool:
    return bool(ENV_SPECIFIC_RE.search(text))



def is_secret(text: str) -> bool:
    return bool(_SECRET_ASSIGN_RE.search(text) or _SECRET_VALUE_RE.search(text))


def classify(text: str, default: str = "fact") -> str:
    rules = [
        ("decision", ("决定", "拍板", "采用", "选定", "改用", "不再使用", "停用", "定稿", "定下")),
        ("lesson", ("教训", "坑", "事故", "误报", "纠正", "踩过", "曾经", "不要再", "失败")),
        ("rule", ("必须", "禁止", "不得", "严禁", "一律", "默认", "铁律", "勿", "只允许", "不要")),
        ("pref", ("偏好", "喜欢", "讨厌", "希望", "习惯", "风格", "直接", "别给", "少给")),
        ("state", ("进行中", "当前", "本周", "下一步", "待办", "进度", "推进", "正在", "计划")),
        ("procedure", ("流程", "步骤", "SOP", "先", "然后", "最后")),
    ]
    for kind, words in rules:
        if any(word in text for word in words):
            return kind
    return default


def split_bullets(text: str) -> list[str]:
    """按行拆条目：支持 -/*/+、1.、以及缩进续行。"""
    items: list[str] = []
    current: list[str] = []
    in_fence = False
    text = strip_frontmatter(text)
    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not stripped or stripped.startswith("#") or stripped.startswith("|"):
            if current:
                items.append(" ".join(current).strip())
                current = []
            continue
        is_bullet = bool(re.match(r"^[-*+]\s+", stripped) or re.match(r"^\d+[.)]\s+", stripped))
        if is_bullet:
            if current:
                items.append(" ".join(current).strip())
            current = [re.sub(r"^([-*+]|\d+[.)])\s+", "", stripped)]
        elif current and (raw.startswith("  ") or raw.startswith("\t")):
            current.append(stripped)
        elif current:
            items.append(" ".join(current).strip())
            current = []
    if current:
        items.append(" ".join(current).strip())
    return [item for item in items if len(item) >= 4]


def split_sections(text: str) -> list[tuple[str, str]]:
    """返回 [(二级标题文本, 正文)]；只按 ## 分。"""
    sections: list[tuple[str, str]] = []
    title = ""
    buffer: list[str] = []
    text = strip_frontmatter(text)
    for line in text.splitlines():
        if line.startswith("## ") and not line.startswith("### "):
            if title or buffer:
                sections.append((title, "\n".join(buffer)))
            title = line[3:].strip()
            buffer = []
        else:
            buffer.append(line)
    if title or buffer:
        sections.append((title, "\n".join(buffer)))
    return sections


def date_from_text(text: str) -> str | None:
    match = re.search(r"(20\d{2})[-/.年](\d{1,2})[-/.月](\d{1,2})", text)
    if not match:
        return None
    year, month, day = (int(part) for part in match.groups())
    return f"{year:04d}-{month:02d}-{day:02d}"


def project_from_path(path: Path) -> str:
    stem = path.stem
    stem = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", stem)
    stem = re.sub(r"^\d{8}-", "", stem)
    return stem.strip() or "未命名"


def emit(items: list[Item], text: str, *, kind: str | None = None, scope: str = "global",
         project: str | None = None, status: str = "confirmed", confidence: float = 0.8,
         source_agent: str = "", source_ref: str = "",
         source_date: str | None = None, default_kind: str = "fact",
         hot: bool = False) -> None:
    text = text.strip()
    if len(text) < 4 or is_secret(text) or is_noise(text):
        return
    # 带 Obsidian 双链的条目可以入库，但不进“常驻规则”（避免注入后出现裸链接）
    if hot and "[[" in text:
        hot = False
    items.append(
        Item(
            text=text,
            kind=kind or classify(text, default_kind),
            scope=scope,
            project=project if scope == "project" else None,
            status=status,
            confidence=confidence,
            source_agent=source_agent,
            source_ref=source_ref,
            source_date=source_date or date_from_text(text),
            hot=hot,
        )
    )
