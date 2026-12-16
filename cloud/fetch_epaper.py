#!/usr/bin/env python3
"""Fetch the Liaoning Daily e-paper for one date."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

BASE = "https://epaper.lnd.com.cn/lnrbepaper/pc"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0 Safari/537.36"
    )
}


def fetch_html(url: str, retries: int = 3) -> str:
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.get(url, headers=HEADERS, timeout=30)
            response.raise_for_status()
            response.encoding = "utf-8"
            return response.text
        except Exception as error:  # noqa: BLE001
            last_error = error
            if attempt + 1 < retries:
                continue
    raise RuntimeError(f"抓取失败：{url}：{last_error}")


def parse_page_list(html: str, layout_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    pages: list[dict] = []
    seen: set[str] = set()
    for anchor in soup.find_all("a", href=re.compile(r"node_\d+\.html")):
        href = anchor.get("href", "")
        if not href or href in seen:
            continue
        text = anchor.get_text(" ", strip=True)
        match = re.match(r"第\s*(\d+)\s*版：(.+)", text)
        if not match:
            continue
        seen.add(href)
        pages.append(
            {
                "page": match.group(1),
                "name": match.group(2).strip(),
                "url": urljoin(layout_url, href),
            }
        )
    return pages


def parse_article_links(html: str, page_url: str) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    items: list[dict] = []
    seen: set[str] = set()
    for anchor in soup.find_all(
        "a", href=re.compile(r"/con/\d{6}/\d{2}/content_\d+\.html")
    ):
        href = anchor.get("href", "")
        url = urljoin(page_url, href)
        title = anchor.get_text(" ", strip=True)
        if not title or url in seen:
            continue
        seen.add(url)
        items.append({"title": title, "url": url})
    return items


def extract_article_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")
    content = soup.select_one(".newsdetatext")
    if content is None:
        content = soup.select_one(".newsconright1")
    if content is None:
        return ""
    paragraphs = []
    for node in content.find_all(["p", "h2", "h3"]):
        text = node.get_text(" ", strip=True)
        text = re.sub(r"\s+", " ", text).strip()
        if text:
            paragraphs.append(text)
    if not paragraphs:
        text = content.get_text(" ", strip=True)
        return re.sub(r"\s+", " ", text).strip()
    return "\n".join(paragraphs)


def fetch_articles(day: date) -> list[dict]:
    yyyymm = day.strftime("%Y%m")
    dd = day.strftime("%d")
    layout_url = f"{BASE}/layout/{yyyymm}/{dd}/node_01.html"
    first_html = fetch_html(layout_url)
    pages = parse_page_list(first_html, layout_url)
    if not pages:
        raise RuntimeError(f"没有解析到版面：{layout_url}")

    articles: list[dict] = []
    seen_text: set[str] = set()
    for page in pages:
        page_html = first_html if page["page"] == "01" else fetch_html(page["url"])
        links = parse_article_links(page_html, page["url"])
        for link in links:
            article_html = fetch_html(link["url"])
            text = extract_article_text(article_html)
            if len(text) < 80:
                continue
            fingerprint = re.sub(r"\s+", "", text)[:160]
            if fingerprint in seen_text:
                continue
            seen_text.add(fingerprint)
            articles.append(
                {
                    "page": page["page"],
                    "page_name": page["name"],
                    "title": link["title"],
                    "url": link["url"],
                    "text": text,
                }
            )
    return articles


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--date",
        default=date.today().isoformat(),
        help="YYYY-MM-DD，默认今天",
    )
    parser.add_argument("--out", help="可选：输出 JSON 文件")
    args = parser.parse_args()
    day = date.fromisoformat(args.date)
    articles = fetch_articles(day)
    payload = {"date": day.isoformat(), "articles": articles}
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    if args.out:
        with open(args.out, "w", encoding="utf-8") as file:
            file.write(text)
        print(f"OK: {args.out} ({len(articles)} articles)", file=sys.stderr)
    else:
        print(text)


if __name__ == "__main__":
    main()
