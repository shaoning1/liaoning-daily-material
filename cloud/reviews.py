#!/usr/bin/env python3
"""Weekly and monthly review generation for the cloud pipeline."""

from __future__ import annotations

import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

from llm import call_deepseek, parse_json_content

ROOT = Path(__file__).resolve().parent.parent


def week_bounds(day: date) -> tuple[date, date]:
    monday = day - timedelta(days=day.weekday())
    return monday, monday + timedelta(days=6)


def month_bounds(day: date) -> tuple[date, date]:
    first = day.replace(day=1)
    next_month = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
    return first, next_month - timedelta(days=1)


def daily_path(day: date) -> Path:
    return ROOT / "01_每日背诵卡" / day.strftime("%Y-%m") / f"{day.isoformat()}.md"


def card_link(day: date) -> str:
    return f"../01_每日背诵卡/{day.strftime('%Y-%m')}/{day.isoformat()}.md"


def read_card(day: date) -> str:
    path = daily_path(day)
    if not path.exists():
        return ""
    return path.read_text(encoding="utf-8")


def card_tags(text: str) -> list[str]:
    for line in text.splitlines():
        if line.startswith("> **标签**："):
            return [tag for tag in re.findall(r"#([^\s#]+)", line)]
    return []


def load_cards(start: date, end: date) -> list[dict]:
    cards = []
    current = start
    while current <= end:
        text = read_card(current)
        if text:
            cards.append(
                {
                    "date": current.isoformat(),
                    "path": daily_path(current),
                    "text": text,
                    "tags": card_tags(text),
                }
            )
        current += timedelta(days=1)
    return cards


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
        items = [item for item in re.split(r"[\n；;]+", value) if item.strip()]
    elif isinstance(value, (list, tuple)):
        items = value
    else:
        items = [value]
    return [clean(item) for item in items if clean(item)]


def card_texts(cards: list[dict]) -> str:
    parts = []
    for card in cards:
        parts.append(f"===== {card['date']} =====\n{card['text']}")
    return "\n\n".join(parts)


def call_json(messages: list[dict]) -> dict:
    content = call_deepseek(messages)
    return parse_json_content(content)


def weekly_messages(day: date, cards: list[dict]) -> list[dict]:
    monday, sunday = week_bounds(day)
    schema = {
        "week_theme": "本周主线，一句话",
        "distribution": [
            {"name": "政治党建", "count": 2, "example": "代表话题"}
        ],
        "top_topics": [
            {"title": "最值得背的热点", "date": "YYYY-MM-DD", "why": "为什么值得背"}
        ],
        "top_quotes": [
            {"text": "金句原文", "date": "YYYY-MM-DD", "source": "来源名称"}
        ],
        "top_cases": [
            {"name": "案例名称", "date": "YYYY-MM-DD", "use": "适用主题"}
        ],
        "review_notes": ["本周最值得回看的点"],
        "next_week": "下周重点",
    }
    user = f"""今天是 {day.isoformat()}，请为 {monday.isoformat()} 至 {sunday.isoformat()} 这一周做周汇总。

【任务】
从下面的每日背诵卡中选出：
- 本周最值得背的 3 个热点
- 本周最值得背的 5 条金句
- 本周最值得复用的 3 个案例
并写清本周主线、主题分布、最值得回看的点和下周重点。

【要求】
1. 只能使用下面每日卡中的内容，不编造。
2. 金句保持原文；写清来源名称和日期。
3. 热点、金句、案例的日期必须在本周的日期范围内。
4. distribution 统计本周各类素材的出现次数，领域用：政治党建、经济改革、文化科技、社会民生、生态文明；可加一行“辽宁特色专题”。
5. top_topics 恰好 3 个，top_quotes 恰好 5 条，top_cases 恰好 3 个。
6. review_notes 写 2—3 条本周最值得回看或容易混淆的点。
7. 只返回 JSON，不要输出解释。字段结构：
{json.dumps(schema, ensure_ascii=False, indent=2)}

【本周每日背诵卡】
{card_texts(cards)}
"""
    return [
        {
            "role": "system",
            "content": "你是辽宁省考素材库的周复盘编辑。只依据提供的每日卡写作，语言精炼。只返回 JSON。",
        },
        {"role": "user", "content": user},
    ]


def monthly_messages(day: date, cards: list[dict]) -> list[dict]:
    start, end = month_bounds(day)
    schema = {
        "month_theme": "本月主线，一句话",
        "top_themes": [{"name": "主题", "why": "为什么值得回看"}],
        "top_quotes": [
            {"text": "金句原文", "date": "YYYY-MM-DD", "source": "来源名称"}
        ],
        "top_cases": [
            {
                "name": "案例名称",
                "date": "YYYY-MM-DD",
                "one_line": "一句话概括",
                "use": "适用主题",
            }
        ],
        "key_data": ["必须记住的数据"],
        "confusions": ["容易记混的点"],
        "next_month": "下月重点",
    }
    user = f"""今天是 {day.isoformat()}，请为 {start.strftime('%Y年%m月')} 做月度复盘。

【任务】
从下面的本月每日背诵卡中选出：
- 本月高频主题 5 个
- 本月必背金句 10 条
- 本月案例 5 个
并整理本月必须记住的数据、容易记混的点和下月重点。

【要求】
1. 只能使用下面每日卡中的内容，不编造。
2. 金句保持原文；写清来源名称和日期。
3. 日期必须在本月范围内。
4. top_themes 恰好 5 个，top_quotes 恰好 10 条，top_cases 恰好 5 个，key_data 3—5 条，confusions 2—3 条。
5. 只返回 JSON，不要输出解释。字段结构：
{json.dumps(schema, ensure_ascii=False, indent=2)}

【本月每日背诵卡】
{card_texts(cards)}
"""
    return [
        {
            "role": "system",
            "content": "你是辽宁省考素材库的月度复盘编辑。只依据提供的每日卡写作，语言精炼。只返回 JSON。",
        },
        {"role": "user", "content": user},
    ]


def normalize_weekly(payload: dict, start: date, end: date) -> dict:
    payload["week_theme"] = clean(payload.get("week_theme"))
    distribution = []
    for item in payload.get("distribution") or []:
        distribution.append(
            {
                "name": clean(item.get("name")),
                "count": clean(item.get("count")),
                "example": clean(item.get("example")),
            }
        )
    payload["distribution"] = distribution
    payload["top_topics"] = [
        {
            "title": clean(item.get("title")),
            "date": clean(item.get("date")),
            "why": clean(item.get("why")),
        }
        for item in payload.get("top_topics") or []
    ]
    payload["top_quotes"] = [
        {
            "text": clean(item.get("text")).strip("“”\""),
            "date": clean(item.get("date")),
            "source": clean(item.get("source")),
        }
        for item in payload.get("top_quotes") or []
    ]
    payload["top_cases"] = [
        {
            "name": clean(item.get("name")),
            "date": clean(item.get("date")),
            "use": clean(item.get("use")),
        }
        for item in payload.get("top_cases") or []
    ]
    payload["review_notes"] = clean_list(payload.get("review_notes"))
    payload["next_week"] = clean(payload.get("next_week"))
    if len(payload["top_topics"]) != 3:
        raise ValueError("周汇总热点应为 3 个")
    if len(payload["top_quotes"]) != 5:
        raise ValueError("周汇总金句应为 5 条")
    if len(payload["top_cases"]) != 3:
        raise ValueError("周汇总案例应为 3 个")
    for item in (
        payload["top_topics"] + payload["top_quotes"] + payload["top_cases"]
    ):
        item_date = date.fromisoformat(item["date"])
        if not (start <= item_date <= end):
            raise ValueError(f"周汇总日期超出范围：{item['date']}")
    return payload


def normalize_monthly(payload: dict, start: date, end: date) -> dict:
    payload["month_theme"] = clean(payload.get("month_theme"))
    payload["top_themes"] = [
        {"name": clean(item.get("name")), "why": clean(item.get("why"))}
        for item in payload.get("top_themes") or []
    ]
    payload["top_quotes"] = [
        {
            "text": clean(item.get("text")).strip("“”\""),
            "date": clean(item.get("date")),
            "source": clean(item.get("source")),
        }
        for item in payload.get("top_quotes") or []
    ]
    payload["top_cases"] = [
        {
            "name": clean(item.get("name")),
            "date": clean(item.get("date")),
            "one_line": clean(item.get("one_line")),
            "use": clean(item.get("use")),
        }
        for item in payload.get("top_cases") or []
    ]
    payload["key_data"] = clean_list(payload.get("key_data"))
    payload["confusions"] = clean_list(payload.get("confusions"))
    payload["next_month"] = clean(payload.get("next_month"))
    if len(payload["top_themes"]) != 5:
        raise ValueError("月度高频主题应为 5 个")
    if len(payload["top_quotes"]) != 10:
        raise ValueError("月度金句应为 10 条")
    if len(payload["top_cases"]) != 5:
        raise ValueError("月度案例应为 5 个")
    if not (3 <= len(payload["key_data"]) <= 5):
        raise ValueError("月度关键数据应为 3—5 条")
    if not (2 <= len(payload["confusions"]) <= 3):
        raise ValueError("月度易混点应为 2—3 条")
    for item in payload["top_quotes"] + payload["top_cases"]:
        item_date = date.fromisoformat(item["date"])
        if not (start <= item_date <= end):
            raise ValueError(f"月度日期超出范围：{item['date']}")
    return payload


def render_weekly(day: date, payload: dict, cards: list[dict]) -> str:
    monday, sunday = week_bounds(day)
    lines = [
        f"# {monday.isoformat()} 至 {sunday.isoformat()} 周汇总",
        "",
        "> **状态**：已完成",
        f"> **本周主题**：{payload['week_theme']}",
        f"> **覆盖天数**：{len(cards)} 天",
        "",
        "## 一、本周每日卡",
        "",
        "| 日期 | 每日卡 | 本周关键词 |",
        "| --- | --- | --- |",
    ]
    for card in cards:
        day_obj = date.fromisoformat(card["date"])
        tags = "、".join(card["tags"])
        lines.append(
            f"| {day_obj.strftime('%m-%d')} | "
            f"[每日卡]({card_link(day_obj)}) | {tags} |"
        )
    lines.extend(
        [
            "",
            "## 二、本周主题分布",
            "",
            "| 领域/专题 | 出现次数 | 代表话题 |",
            "| --- | --- | --- |",
        ]
    )
    for item in payload["distribution"]:
        lines.append(
            f"| {item['name']} | {item['count']} | {item['example']} |"
        )
    lines.extend(
        [
            "",
            "## 三、本周精选",
            "",
            "### 本周最值得背的 3 个热点",
            "",
        ]
    )
    for index, item in enumerate(payload["top_topics"], start=1):
        lines.append(
            f"{index}. **{item['title']}**（{item['date']}）：{item['why']}"
        )
    lines.extend(["", "### 本周最值得背的 5 条金句", ""])
    for index, item in enumerate(payload["top_quotes"], start=1):
        lines.append(
            f"{index}. “{item['text']}”——{item['source']}（{item['date']}）"
        )
    lines.extend(["", "### 本周最值得复用的 3 个案例", ""])
    for index, item in enumerate(payload["top_cases"], start=1):
        lines.append(
            f"{index}. **{item['name']}**（{item['date']}）：{item['use']}"
        )
    lines.extend(
        [
            "",
            "## 四、本周闭卷检查",
            "",
            "- [ ] 能说出本周每天的“闭眼速记”",
            "- [ ] 能不看原文说出本周 5 条金句",
            "- [ ] 能用“问题—做法—结果—启示”复述 3 个案例",
            "- [ ] 能说出本周 3 个高频主题",
            "- [ ] 能说出本周新增的 3 个数据或专有名词",
            "",
            "## 五、遗忘点与下周计划",
            "",
        ]
    )
    for note in payload["review_notes"]:
        lines.append(f"- {note}")
    if payload["next_week"]:
        lines.append(f"- **下周重点**：{payload['next_week']}")
    lines.append("")
    return "\n".join(lines)


def render_monthly(day: date, payload: dict, cards: list[dict]) -> str:
    start, end = month_bounds(day)
    lines = [
        f"# {start.strftime('%Y年%m月')} 月度复盘",
        "",
        "> **状态**：已完成",
        f"> **本月主线**：{payload['month_theme']}",
        f"> **覆盖天数**：{len(cards)} 天",
        "",
        "## 一、本月每日卡",
        "",
        "| 日期 | 每日卡 | 备注 |",
        "| --- | --- | --- |",
    ]
    for card in cards:
        day_obj = date.fromisoformat(card["date"])
        lines.append(
            f"| {day_obj.strftime('%m-%d')} | [每日卡]({card_link(day_obj)}) |  |"
        )
    lines.extend(
        [
            "",
            "## 二、本月高频主题",
            "",
            "| 排名 | 主题 | 为什么值得回看 |",
            "| --- | --- | --- |",
        ]
    )
    for index, item in enumerate(payload["top_themes"], start=1):
        lines.append(f"| {index} | {item['name']} | {item['why']} |")
    lines.extend(["", "## 三、本月必背金句（10 条）", ""])
    for index, item in enumerate(payload["top_quotes"], start=1):
        lines.append(
            f"{index}. “{item['text']}”——{item['source']}（{item['date']}）"
        )
    lines.extend(
        [
            "",
            "## 四、本月案例矩阵",
            "",
            "| 案例 | 一句话 | 适用主题 | 日期 |",
            "| --- | --- | --- | --- |",
        ]
    )
    for item in payload["top_cases"]:
        lines.append(
            f"| {item['name']} | {item['one_line']} | {item['use']} | {item['date']} |"
        )
    lines.extend(
        [
            "",
            "## 五、关键数据与易混点",
            "",
            "### 必须记住的数据",
            "",
        ]
    )
    for item in payload["key_data"]:
        lines.append(f"- {item}")
    lines.extend(["", "### 容易记混的", ""])
    for item in payload["confusions"]:
        lines.append(f"- {item}")
    lines.extend(
        [
            "",
            "## 六、闭卷自测",
            "",
            "- [ ] 闭卷说出本月前 5 个高频主题",
            "- [ ] 闭卷写出 10 条金句中的 7 条",
            "- [ ] 用 3 个案例各写一段 100 字论证",
            "- [ ] 说清本月 3 个重要会议的召开时间和核心部署",
            "- [ ] 说清“2211”“五大安全”“三个期”“五个环境”等专有名词",
            "",
            "## 七、下月重点",
            "",
            f"- **下月主攻**：{payload['next_month']}",
            "",
        ]
    )
    return "\n".join(lines)


def _already_final(path: Path) -> bool:
    if not path.exists():
        return False
    return "**状态**：已完成" in path.read_text(encoding="utf-8")


def generate_weekly(day: date, force: bool = False) -> bool:
    if day.weekday() != 6:
        return False
    monday, sunday = week_bounds(day)
    path = ROOT / "03_每周汇总" / f"{monday.isoformat()}_{sunday.strftime('%m-%d')}.md"
    if _already_final(path) and not force:
        return False
    cards = load_cards(monday, sunday)
    if not cards:
        print("每周汇总：本周没有每日卡，跳过", file=sys.stderr)
        return False
    messages = weekly_messages(day, cards)
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            payload = normalize_weekly(call_json(messages), monday, sunday)
            break
        except Exception as error:  # noqa: BLE001
            last_error = error
            print(f"[weekly] attempt {attempt + 1} failed: {error}", file=sys.stderr)
            if attempt == 0:
                messages = messages + [
                    {
                        "role": "user",
                        "content": f"上次输出不合格：{error}。请重新输出完整 JSON，"
                        "确保 3 个热点、5 条金句、3 个案例，日期在本周且来自每日卡。",
                    }
                ]
    else:
        raise RuntimeError(f"周汇总生成失败：{last_error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_weekly(day, payload, cards), encoding="utf-8")
    print(f"WROTE: {path}", file=sys.stderr)
    return True


def generate_monthly(day: date, force: bool = False) -> bool:
    start, end = month_bounds(day)
    if day != end:
        return False
    path = ROOT / "04_每月复盘" / f"{start.strftime('%Y-%m')}.md"
    if _already_final(path) and not force:
        return False
    cards = load_cards(start, end)
    if not cards:
        print("月度复盘：本月没有每日卡，跳过", file=sys.stderr)
        return False
    messages = monthly_messages(day, cards)
    last_error: Exception | None = None
    for attempt in range(2):
        try:
            payload = normalize_monthly(call_json(messages), start, end)
            break
        except Exception as error:  # noqa: BLE001
            last_error = error
            print(f"[monthly] attempt {attempt + 1} failed: {error}", file=sys.stderr)
            if attempt == 0:
                messages = messages + [
                    {
                        "role": "user",
                        "content": f"上次输出不合格：{error}。请重新输出完整 JSON，"
                        "确保 5 个主题、10 条金句、5 个案例、3—5 条数据、2—3 条易混点。",
                    }
                ]
    else:
        raise RuntimeError(f"月度复盘生成失败：{last_error}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_monthly(day, payload, cards), encoding="utf-8")
    print(f"WROTE: {path}", file=sys.stderr)
    return True


def maybe_generate_reviews(day: date, force: bool = False) -> bool:
    changed = False
    changed = generate_weekly(day, force=force) or changed
    changed = generate_monthly(day, force=force) or changed
    return changed
