#!/usr/bin/env python3
"""Build the mobile app manifest from the Markdown library."""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MOBILE = Path(__file__).resolve().parent


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def first_h1(text: str, fallback: str) -> str:
    for line in text.splitlines():
        if line.startswith("# "):
            return line[2:].strip()
    return fallback


def parse_daily(path: Path) -> dict:
    text = read_text(path)
    title = first_h1(text, path.stem)
    day_match = re.search(r"第\s*(\d+)\s*天", title)
    tags: list[str] = []
    summary = ""
    for line in text.splitlines():
        if line.startswith("> **标签**："):
            tags = [tag.strip() for tag in re.findall(r"#([^\s#]+)", line)]
        elif line.startswith("> **今日主线**："):
            summary = line.split("：", 1)[1].strip()
    return {
        "date": path.stem,
        "day": int(day_match.group(1)) if day_match else None,
        "title": title,
        "summary": summary,
        "tags": tags,
        "path": path.relative_to(ROOT).as_posix(),
    }


def sorted_markdown(pattern: str, reverse: bool = True) -> list[Path]:
    return sorted(ROOT.glob(pattern), key=lambda p: p.stem, reverse=reverse)


def build_manifest() -> dict:
    daily_paths = sorted(ROOT.glob("01_每日背诵卡/*/*.md"), reverse=True)
    daily = [parse_daily(path) for path in daily_paths]
    daily.sort(key=lambda item: item["date"], reverse=True)

    category_defs = [
        ("politics", "政治党建", "01_政治党建.md", "党的领导、政治生态、干部担当"),
        ("economy", "经济改革", "02_经济改革.md", "营商环境、现代化产业体系、科技创新"),
        ("culture", "文化科技", "03_文化科技.md", "文化自信、非遗传承、文旅体商融合"),
        ("society", "社会民生", "04_社会民生.md", "就业增收、养老托育、基层治理"),
        ("ecology", "生态文明", "05_生态文明.md", "绿色转型、生态修复、美丽辽宁"),
        ("liaoning", "辽宁特色专题", "06_辽宁特色专题.md", "全面振兴、营商环境、基层治理、文旅等"),
        ("quotes", "金句库", "07_金句库.md", "按主题沉淀的写作金句"),
        ("cases", "案例库", "08_案例库.md", "可复用的辽宁本地案例"),
        ("facts", "时政常识", "09_时政常识.md", "会议、文件、数据与硬信息"),
        ("interview", "面试表达", "10_面试表达.md", "每日一题与答题提纲"),
    ]
    categories = []
    for cat_id, title, rel_path, desc in category_defs:
        path = ROOT / "02_分类素材库" / rel_path
        if path.exists():
            categories.append(
                {
                    "id": cat_id,
                    "title": title,
                    "desc": desc,
                    "path": path.relative_to(ROOT).as_posix(),
                }
            )

    weekly = []
    for path in sorted_markdown("03_每周汇总/*.md"):
        weekly.append(
            {
                "title": first_h1(read_text(path), path.stem),
                "path": path.relative_to(ROOT).as_posix(),
            }
        )

    monthly = []
    for path in sorted_markdown("04_每月复盘/*.md"):
        monthly.append(
            {
                "title": first_h1(read_text(path), path.stem),
                "path": path.relative_to(ROOT).as_posix(),
            }
        )

    guides = []
    for rel_path, title in (("00_使用说明.md", "使用说明"),):
        path = ROOT / rel_path
        if path.exists():
            guides.append({"title": title, "path": rel_path})

    return {
        "version": 1,
        "generatedAt": dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "app": {
            "name": "辽报素材库",
            "tagline": "每天 5 个热点 · 8 条金句 · 3 个案例",
        },
        "daily": daily,
        "categories": categories,
        "weekly": weekly,
        "monthly": monthly,
        "guides": guides,
    }


def write_manifest() -> dict:
    manifest = build_manifest()
    out = MOBILE / "manifest.json"
    out.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return manifest


if __name__ == "__main__":
    manifest = write_manifest()
    print(f"OK: {MOBILE / 'manifest.json'}")
    print(f"DAILY: {len(manifest['daily'])}")
    print(f"CATEGORIES: {len(manifest['categories'])}")
    print(f"WEEKLY: {len(manifest['weekly'])}")
    print(f"MONTHLY: {len(manifest['monthly'])}")
