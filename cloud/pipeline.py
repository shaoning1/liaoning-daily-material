#!/usr/bin/env python3
"""Cloud daily pipeline for the Liaoning Daily study library."""

from __future__ import annotations

import argparse
import sys
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "cloud"))
sys.path.insert(0, str(ROOT / "mobile"))

from daily import (  # noqa: E402
    daily_card_path,
    normalize_payload,
    render_daily,
    save_state,
    update_library,
    validate_daily,
    write_daily_card,
)
from fetch_epaper import fetch_articles  # noqa: E402
from llm import call_deepseek, parse_json_content  # noqa: E402
from prompts import build_daily_messages  # noqa: E402
from reviews import maybe_generate_reviews  # noqa: E402

START_DATE = date(2026, 12, 16)
REFERENCE_PATH = ROOT / "01_每日背诵卡" / "2026-12" / "2026-12-16.md"


def date_from_environment() -> date:
    return datetime.now(ZoneInfo("Asia/Shanghai")).date()


def source_map_from_articles(articles: list[dict]) -> dict[str, dict]:
    return {
        f"S{index}": article for index, article in enumerate(articles, start=1)
    }


def load_reference() -> str:
    if REFERENCE_PATH.exists():
        return REFERENCE_PATH.read_text(encoding="utf-8")
    return ""


def latest_daily_date() -> date | None:
    dates: list[date] = []
    for path in (ROOT / "01_每日背诵卡").glob("*/*.md"):
        match = re.fullmatch(r"(\d{4}-\d{2}-\d{2})\.md", path.name)
        if match:
            dates.append(date.fromisoformat(match.group(1)))
    return max(dates) if dates else None


def generate_payload(day: date, day_number: int, articles: list[dict]) -> tuple[dict, dict[str, dict]]:
    source_map = source_map_from_articles(articles)
    messages = build_daily_messages(
        day.isoformat(),
        day_number,
        articles,
        load_reference(),
    )
    last_error: Exception | None = None
    for attempt in range(2):
        content = call_deepseek(messages)
        try:
            raw = parse_json_content(content)
            payload = normalize_payload(raw)
            validate_daily(payload, source_map)
            return payload, source_map
        except Exception as error:  # noqa: BLE001
            last_error = error
            print(f"[pipeline] attempt {attempt + 1} validation failed: {error}", file=sys.stderr)
            if attempt == 0:
                messages = messages + [
                    {"role": "assistant", "content": content},
                    {
                        "role": "user",
                        "content": (
                            "上次输出没有通过校验："
                            f"{error}。请只返回完整、合法的 JSON，"
                            "确保热点恰好 5 个、金句恰好 8 条、案例恰好 3 个、"
                            "时政常识 3—4 条、选读 1—2 条，且每条都有有效的 source_ids。"
                        ),
                    },
                ]
    raise RuntimeError(f"生成结果校验失败：{last_error}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--date",
        help="YYYY-MM-DD；不给时自动从最新一张卡往后找下一张（用于补跑/定时任务）",
    )
    parser.add_argument("--force", action="store_true", help="覆盖当天已有卡")
    parser.add_argument("--dry-run", action="store_true", help="只生成预览，不写入素材库")
    args = parser.parse_args()

    explicit_date = bool(args.date)
    if explicit_date:
        day = date.fromisoformat(args.date)
    else:
        latest = latest_daily_date()
        today = date_from_environment()
        day = START_DATE if latest is None else latest + timedelta(days=1)
        if day > today:
            print(
                f"SKIP: 最新卡片是 {latest}，下一张应为 {day}，超过今天 {today}，先不生成"
            )
            return

    day_number = (day - START_DATE).days + 1
    card_path = daily_card_path(day)

    if card_path.exists() and not args.force:
        print(f"SKIP: {card_path} 已存在（用 --force 覆盖）")
        if not args.dry_run:
            try:
                changed = maybe_generate_reviews(day, force=args.force)
            except Exception as error:  # noqa: BLE001
                print(f"[reviews] 生成失败，保留每日卡不动：{error}", file=sys.stderr)
                changed = False
            if changed:
                from build_manifest import write_manifest  # noqa: E402

                write_manifest()
        return
    if day_number < 1:
        raise SystemExit("日期早于素材库起始日 2026-12-16")

    print(f"DATE: {day.isoformat()} DAY: {day_number}")
    try:
        articles = fetch_articles(day)
    except Exception as error:  # noqa: BLE001
        if not explicit_date and "404" in str(error):
            print(f"SKIP: {day} 的辽宁日报数字报尚未发布：{error}")
            return
        raise
    print(f"ARTICLES: {len(articles)}", file=sys.stderr)
    if not articles:
        raise SystemExit("没有抓到文章")

    payload, source_map = generate_payload(day, day_number, articles)
    print(
        f"OK: topics={len(payload['topics'])} quotes={len(payload['quotes'])} "
        f"cases={len(payload['cases'])} facts={len(payload['facts'])} "
        f"selected={len(payload['selected'])}",
        file=sys.stderr,
    )

    content = render_daily(payload, day.isoformat(), day_number, source_map)
    if args.dry_run:
        preview_dir = ROOT / "cloud" / "preview"
        preview_dir.mkdir(parents=True, exist_ok=True)
        preview_path = preview_dir / f"{day.isoformat()}.md"
        preview_path.write_text(content, encoding="utf-8")
        print(f"DRY RUN: {preview_path}")
        print(content)
        return

    write_daily_card(day, content)
    update_library(day, payload, source_map)
    save_state(day, payload, source_map)
    try:
        maybe_generate_reviews(day, force=args.force)
    except Exception as error:  # noqa: BLE001
        print(f"[reviews] 生成失败，先发布每日卡：{error}", file=sys.stderr)

    from build_manifest import write_manifest  # noqa: E402

    manifest = write_manifest()
    print(
        f"WROTE: {card_path} (daily={len(manifest['daily'])}, "
        f"weekly={len(manifest['weekly'])}, monthly={len(manifest['monthly'])})"
    )


if __name__ == "__main__":
    main()
