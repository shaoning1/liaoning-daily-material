#!/usr/bin/env python3
"""Render a daily card and update the Markdown library."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
STATE_DIR = ROOT / "cloud" / "state"

DOMAIN_LABELS = {
    "politics": "政治党建",
    "economy": "经济改革",
    "culture": "文化科技",
    "society": "社会民生",
    "ecology": "生态文明",
}

DOMAIN_FILES = {
    "politics": "01_政治党建.md",
    "economy": "02_经济改革.md",
    "culture": "03_文化科技.md",
    "society": "04_社会民生.md",
    "ecology": "05_生态文明.md",
}


def clean(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        value = "；".join(str(item) for item in value)
    return re.sub(r"\s+", " ", str(value)).strip()


def clean_list(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = re.split(r"[；;\n]+", value)
    elif isinstance(value, (list, tuple)):
        items = value
    else:
        items = [value]
    return [clean(item) for item in items if clean(item)]


def escape_cell(value: object) -> str:
    return clean(value).replace("|", "\\|")


def normalize_source_ids(value: object) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        items = re.split(r"[,，、\s]+", value)
    elif isinstance(value, (list, tuple)):
        items = []
        for item in value:
            items.extend(re.split(r"[,，、\s]+", str(item)))
    else:
        items = [str(value)]
    result: list[str] = []
    for item in items:
        item = item.strip().upper()
        if not item:
            continue
        if re.fullmatch(r"\d+", item):
            item = f"S{int(item)}"
        if re.fullmatch(r"S\d+", item) and item not in result:
            result.append(item)
    return result


def normalize_payload(payload: dict) -> dict:
    payload = payload or {}
    for key in ("main_line", "memory_hook", "tags", "topics", "quotes", "cases", "facts", "selected"):
        if key not in payload:
            raise ValueError(f"缺少字段：{key}")

    payload["main_line"] = clean(payload.get("main_line"))
    payload["memory_hook"] = clean(payload.get("memory_hook"))
    payload["tags"] = [tag.lstrip("#") for tag in clean_list(payload.get("tags"))]

    topics = []
    for item in payload.get("topics") or []:
        topics.append(
            {
                "title": clean(item.get("title")),
                "keywords": clean_list(item.get("keywords")),
                "what": clean(item.get("what")),
                "why": clean(item.get("why")),
                "angles": clean_list(item.get("angles")),
                "linking": clean(item.get("linking")),
                "use_cases": clean(item.get("use_cases")),
                "domain": clean(item.get("domain")),
                "special": clean_list(item.get("special")),
                "source_ids": normalize_source_ids(item.get("source_ids")),
            }
        )
    payload["topics"] = topics

    quotes = []
    for item in payload.get("quotes") or []:
        quotes.append(
            {
                "text": clean(item.get("text")).strip("“”\""),
                "usage": clean(item.get("usage")),
                "how": clean(item.get("how")),
                "source": clean(item.get("source")),
                "source_ids": normalize_source_ids(item.get("source_ids")),
            }
        )
    payload["quotes"] = quotes

    cases = []
    for item in payload.get("cases") or []:
        cases.append(
            {
                "title": clean(item.get("title")),
                "one_line": clean(item.get("one_line")),
                "details": clean(item.get("details")),
                "lesson": clean(item.get("lesson")),
                "usage": clean(item.get("usage")),
                "source_ids": normalize_source_ids(item.get("source_ids")),
            }
        )
    payload["cases"] = cases

    facts = []
    for item in payload.get("facts") or []:
        facts.append(
            {
                "title": clean(item.get("title")),
                "content": clean(item.get("content")),
                "source_ids": normalize_source_ids(item.get("source_ids")),
            }
        )
    payload["facts"] = facts

    selected = []
    for item in payload.get("selected") or []:
        selected.append(
            {
                "title": clean(item.get("title")),
                "content": clean(item.get("content")),
                "source_ids": normalize_source_ids(item.get("source_ids")),
            }
        )
    payload["selected"] = selected

    interview = payload.get("interview") or {}
    payload["interview"] = {
        "question": clean(interview.get("question")),
        "framework": clean_list(interview.get("framework")),
        "opening": clean(interview.get("opening")),
        "material": clean(interview.get("material")),
    }
    return payload


def validate_daily(payload: dict, source_map: dict[str, dict]) -> None:
    if len(payload["topics"]) != 5:
        raise ValueError(f"热点数量应为 5，实际为 {len(payload['topics'])}")
    if len(payload["quotes"]) != 8:
        raise ValueError(f"金句数量应为 8，实际为 {len(payload['quotes'])}")
    if len(payload["cases"]) != 3:
        raise ValueError(f"案例数量应为 3，实际为 {len(payload['cases'])}")
    if not (3 <= len(payload["facts"]) <= 4):
        raise ValueError(f"时政常识数量应为 3—4，实际为 {len(payload['facts'])}")
    if not (1 <= len(payload["selected"]) <= 2):
        raise ValueError(f"选读数量应为 1—2，实际为 {len(payload['selected'])}")
    if not payload["interview"]["question"] or not payload["interview"]["framework"]:
        raise ValueError("面试题不完整")

    for group_name in ("topics", "quotes", "cases", "facts", "selected"):
        for item in payload[group_name]:
            missing = [sid for sid in item.get("source_ids", []) if sid not in source_map]
            if missing:
                raise ValueError(f"{group_name} 引用了不存在的来源：{missing}")
            if not item.get("source_ids"):
                raise ValueError(f"{group_name} 有一条内容没有 source_ids")

    for topic in payload["topics"]:
        if topic["domain"] not in DOMAIN_LABELS:
            raise ValueError(f"无效领域：{topic['domain']}")
        if not topic["title"] or not topic["what"] or not topic["why"]:
            raise ValueError("热点缺少标题、事实或考点")


def source_links(ids: list[str], source_map: dict[str, dict]) -> str:
    links = []
    for sid in ids:
        article = source_map.get(sid)
        if article:
            links.append(f"[{article['title']}]({article['url']})")
    return "；".join(links)


def source_label(ids: list[str], source_map: dict[str, dict], fallback: str = "") -> str:
    if fallback:
        return fallback
    if ids and ids[0] in source_map:
        return source_map[ids[0]]["title"]
    return "来源缺失"


def render_daily(payload: dict, date_str: str, day_number: int, source_map: dict[str, dict]) -> str:
    used_ids: list[str] = []

    def remember(ids: list[str]) -> None:
        for sid in ids:
            if sid not in used_ids:
                used_ids.append(sid)

    tags = " ".join(f"#{tag}" for tag in payload["tags"])
    lines: list[str] = []
    lines.append(f"# {date_str} 每日背诵卡（第 {day_number} 天）")
    lines.append("")
    lines.append(f"> **今日主线**：{payload['main_line']}")
    lines.append(f"> **闭眼速记**：{payload['memory_hook']}")
    lines.append(f"> **标签**：{tags}")
    lines.append(
        f"> **今日量**：5 个热点 · 8 条金句 · 3 个案例 + "
        f"时政常识 {len(payload['facts'])} 条 + 面试 1 题"
    )
    lines.append("")
    lines.append("## 一、5 个热点（背标题 + 关键词）")
    lines.append("")
    for index, topic in enumerate(payload["topics"], start=1):
        remember(topic["source_ids"])
        lines.append(f"- [ ] **{index}. {topic['title']}**")
        lines.append(f"  - 关键词：{'、'.join(topic['keywords'])}")
        lines.append(f"  - 发生了什么：{topic['what']}")
        lines.append(f"  - 为什么值得考：{topic['why']}")
        lines.append(f"  - 可用观点：{'；'.join(topic['angles'])}")
        if topic["linking"]:
            lines.append(f"  - 关联金句/案例：{topic['linking']}")
        if topic["use_cases"]:
            lines.append(f"  - 用例：{topic['use_cases']}")
        special = "、".join(topic["special"])
        category = DOMAIN_LABELS[topic["domain"]]
        lines.append(
            f"  - 归类：{category}" + (f"；{special}" if special else "")
        )
        lines.append(f"  - 来源：{source_links(topic['source_ids'], source_map)}")
        lines.append("")

    lines.append("## 二、8 条金句（背原文 + 用场）")
    lines.append("")
    for index, quote in enumerate(payload["quotes"], start=1):
        remember(quote["source_ids"])
        lines.append(f"- [ ] **{index}. “{quote['text']}”**")
        lines.append(f"  - 适用：{quote['usage']}")
        lines.append(f"  - 怎么用：{quote['how']}")
        label = source_label(quote["source_ids"], source_map, quote.get("source", ""))
        lines.append(f"  - 来源：{label}")
        lines.append("")

    lines.append("## 三、3 个案例（记一句话 + 细节）")
    lines.append("")
    for index, case in enumerate(payload["cases"], start=1):
        remember(case["source_ids"])
        lines.append(f"- [ ] **{index}. {case['title']}**")
        lines.append(f"  - 一句话：{case['one_line']}")
        lines.append(f"  - 关键细节/数据：{case['details']}")
        lines.append(f"  - 可迁移启示：{case['lesson']}")
        if case["usage"]:
            lines.append(f"  - 适用：{case['usage']}")
        lines.append(f"  - 来源：{source_links(case['source_ids'], source_map)}")
        lines.append("")

    lines.append(f"## 四、时政常识（{len(payload['facts'])} 条）")
    lines.append("")
    for fact in payload["facts"]:
        remember(fact["source_ids"])
        links = source_links(fact["source_ids"], source_map)
        lines.append(f"- **{fact['title']}**：{fact['content']}（来源：{links}）")
    lines.append("")

    interview = payload["interview"]
    lines.append("## 五、面试演练（1 题）")
    lines.append("")
    lines.append(f"**题目**：{interview['question']}")
    lines.append("")
    lines.append("**答题框架**：")
    for index, item in enumerate(interview["framework"], start=1):
        lines.append(f"{index}. {item}")
    lines.append("")
    if interview["opening"]:
        lines.append(f"**开口句**：{interview['opening']}")
        lines.append("")
    if interview["material"]:
        lines.append(f"**加分素材**：{interview['material']}")
        lines.append("")

    lines.append("## 六、选读（不要求背）")
    lines.append("")
    for item in payload["selected"]:
        remember(item["source_ids"])
        lines.append(
            f"- **{item['title']}**：{item['content']}"
            f"（来源：{source_links(item['source_ids'], source_map)}）"
        )
    lines.append("")
    lines.append("## 七、复习与来源")
    lines.append("")
    lines.append("- [ ] 今日闭卷：5 个热点标题 + 8 条金句首句 + 3 个案例一句话")
    lines.append("- [ ] 明日早读回看本卡 3 分钟")
    lines.append("- [ ] 本周日更新周汇总")
    lines.append("- [ ] 本月末更新月度复盘")
    lines.append("")
    lines.append("**今日参考来源**：")
    lines.append("")
    for sid in used_ids:
        article = source_map.get(sid)
        if article:
            lines.append(f"- [{article['title']}]({article['url']})")
    lines.append("")
    lines.append(
        "**分类归档**："
        "[政治党建](../../02_分类素材库/01_政治党建.md) · "
        "[经济改革](../../02_分类素材库/02_经济改革.md) · "
        "[文化科技](../../02_分类素材库/03_文化科技.md) · "
        "[社会民生](../../02_分类素材库/04_社会民生.md) · "
        "[生态文明](../../02_分类素材库/05_生态文明.md) · "
        "[辽宁特色专题](../../02_分类素材库/06_辽宁特色专题.md)"
    )
    lines.append("")
    return "\n".join(lines)


def daily_card_path(day: date) -> Path:
    return ROOT / "01_每日背诵卡" / day.strftime("%Y-%m") / f"{day.isoformat()}.md"


def daily_link_from_category(day: date) -> str:
    return f"../01_每日背诵卡/{day.strftime('%Y-%m')}/{day.isoformat()}.md"


def write_daily_card(day: date, content: str) -> Path:
    path = daily_card_path(day)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def save_state(day: date, payload: dict, source_map: dict[str, dict]) -> None:
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    state = {
        "date": day.isoformat(),
        "payload": payload,
        "sources": [
            {
                "id": sid,
                "title": article["title"],
                "url": article["url"],
                "page": article["page"],
                "page_name": article["page_name"],
            }
            for sid, article in source_map.items()
        ],
    }
    (STATE_DIR / f"{day.isoformat()}.json").write_text(
        json.dumps(state, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _insert_table_rows(path: Path, day: date, topics: list[dict]) -> None:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    header_marker = "| 日期 | 话题 | 一句话要点 | 详见 |"
    try:
        header_index = next(
            index for index, line in enumerate(lines) if line.strip() == header_marker
        )
    except StopIteration:
        lines.append("")
        lines.append(f"## {day.isoformat()}")
        for topic in topics:
            lines.append(
                f"- **{topic['title']}**：{topic['why']} → "
                f"[每日卡]({daily_link_from_category(day)})"
            )
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return

    insert_at = header_index + 2
    while insert_at < len(lines) and lines[insert_at].startswith("|"):
        insert_at += 1

    new_rows: list[str] = []
    for topic in topics:
        title = escape_cell(topic["title"])
        why = escape_cell(topic["why"])
        order = escape_cell(topic["title"])
        row = (
            f"| {day.isoformat()} | {title} | {why} | "
            f"[每日卡 {day.strftime('%m-%d')}]({daily_link_from_category(day)}) |"
        )
        if any(
            day.isoformat() in line and order in line for line in lines
        ):
            continue
        new_rows.append(row)
    if new_rows:
        lines[insert_at:insert_at] = new_rows
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def update_domain_indexes(day: date, topics: list[dict]) -> None:
    for domain, filename in DOMAIN_FILES.items():
        domain_topics = [topic for topic in topics if topic["domain"] == domain]
        if not domain_topics:
            continue
        _insert_table_rows(ROOT / "02_分类素材库" / filename, day, domain_topics)


def _append_once(path: Path, date_str: str, heading: str, body: str) -> None:
    text = path.read_text(encoding="utf-8")
    if re.search(rf"^###\s+{re.escape(date_str)}\s*$", text, re.M):
        return
    if "## 每日新增（云端）" not in text:
        text = text.rstrip() + "\n\n## 每日新增（云端）\n"
    text = text.rstrip() + f"\n### {date_str}\n\n{body.strip()}\n"
    path.write_text(text, encoding="utf-8")


def update_special_index(day: date, topics: list[dict]) -> None:
    path = ROOT / "02_分类素材库" / "06_辽宁特色专题.md"
    text = path.read_text(encoding="utf-8")
    if f"### {day.isoformat()}" in text:
        return
    lines = []
    for topic in topics:
        if not topic["special"]:
            continue
        special = "、".join(topic["special"])
        lines.append(
            f"- **{topic['title']}**（{special}）→ "
            f"[每日卡]({daily_link_from_category(day)})"
        )
    if not lines:
        return
    text = text.rstrip()
    if "## 每日新增（云端）" not in text:
        text += "\n\n## 每日新增（云端）"
    text += f"\n\n### {day.isoformat()}\n\n" + "\n".join(lines) + "\n"
    path.write_text(text, encoding="utf-8")


def update_quote_library(day: date, quotes: list[dict], source_map: dict[str, dict]) -> None:
    body_lines = []
    for quote in quotes:
        label = source_label(quote["source_ids"], source_map, quote.get("source", ""))
        body_lines.append(f"- **“{quote['text']}”**")
        body_lines.append(f"  - 适用：{quote['usage']}")
        body_lines.append(f"  - 用法：{quote['how']}")
        body_lines.append(f"  - 来源：{label}")
        body_lines.append("")
    _append_once(
        ROOT / "02_分类素材库" / "07_金句库.md",
        day.isoformat(),
        f"### {day.isoformat()}",
        "\n".join(body_lines),
    )


def update_case_library(day: date, cases: list[dict], source_map: dict[str, dict]) -> None:
    body_lines = []
    for case in cases:
        body_lines.append(f"- **{case['title']}**")
        body_lines.append(f"  - 一句话：{case['one_line']}")
        body_lines.append(f"  - 关键细节/数据：{case['details']}")
        body_lines.append(f"  - 可迁移启示：{case['lesson']}")
        if case["usage"]:
            body_lines.append(f"  - 适用：{case['usage']}")
        body_lines.append(f"  - 来源：{source_links(case['source_ids'], source_map)}")
        body_lines.append("")
    _append_once(
        ROOT / "02_分类素材库" / "08_案例库.md",
        day.isoformat(),
        f"### {day.isoformat()}",
        "\n".join(body_lines),
    )


def append_date_section(path: Path, day: date, body: str) -> None:
    text = path.read_text(encoding="utf-8")
    if re.search(rf"^##\s+{re.escape(day.isoformat())}\s*$", text, re.M):
        return
    path.write_text(
        text.rstrip() + f"\n\n## {day.isoformat()}\n\n{body.strip()}\n",
        encoding="utf-8",
    )


def update_facts(day: date, facts: list[dict], source_map: dict[str, dict]) -> None:
    lines = []
    for fact in facts:
        lines.append(
            f"- **{fact['title']}**：{fact['content']}"
            f"（来源：{source_links(fact['source_ids'], source_map)}）"
        )
    append_date_section(
        ROOT / "02_分类素材库" / "09_时政常识.md",
        day,
        "\n".join(lines),
    )


def update_interview(day: date, interview: dict) -> None:
    lines = [
        f"**题目**：{interview['question']}",
        "",
        "**答题框架**：",
    ]
    for index, item in enumerate(interview["framework"], start=1):
        lines.append(f"{index}. {item}")
    if interview["opening"]:
        lines.extend(["", f"**开口句**：{interview['opening']}"])
    if interview["material"]:
        lines.extend(["", f"**加分素材**：{interview['material']}"])
    append_date_section(
        ROOT / "02_分类素材库" / "10_面试表达.md",
        day,
        "\n".join(lines),
    )


def update_checkin(day: date) -> None:
    path = ROOT / "05_打卡与进度" / "每日打卡表.md"
    text = path.read_text(encoding="utf-8")
    pattern = re.compile(
        rf"^(\|\s*{re.escape(day.isoformat())}\s*\|[^|]*\|[^|]*\|\s*)☐(\s*\|\s*)$",
        re.M,
    )
    new_text, count = pattern.subn(r"\1✅\2", text)
    if count:
        path.write_text(new_text, encoding="utf-8")


def update_library(day: date, payload: dict, source_map: dict[str, dict]) -> None:
    update_domain_indexes(day, payload["topics"])
    update_special_index(day, payload["topics"])
    update_quote_library(day, payload["quotes"], source_map)
    update_case_library(day, payload["cases"], source_map)
    update_facts(day, payload["facts"], source_map)
    update_interview(day, payload["interview"])
    update_checkin(day)
