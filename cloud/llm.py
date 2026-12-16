#!/usr/bin/env python3
"""Minimal DeepSeek API client for the cloud pipeline."""

from __future__ import annotations

import json
import os
import sys
import time

import requests

BASE_URL = os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com")
MODEL = os.environ.get("DEEPSEEK_MODEL", "deepseek-flash")


def call_deepseek(
    messages: list[dict],
    *,
    json_mode: bool = True,
    temperature: float = 0.3,
    max_tokens: int = 18000,
    timeout: int = 600,
    retries: int = 3,
) -> str:
    api_key = os.environ.get("DEEPSEEK_API_KEY")
    if not api_key:
        raise RuntimeError("缺少环境变量 DEEPSEEK_API_KEY")

    payload: dict = {
        "model": MODEL,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "thinking": {"type": "disabled"},
        "stream": False,
    }
    if json_mode:
        payload["response_format"] = {"type": "json_object"}

    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.post(
                f"{BASE_URL.rstrip('/')}/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
                timeout=timeout,
            )
            if response.status_code in (429, 500, 502, 503, 504):
                raise RuntimeError(
                    f"DeepSeek 暂时不可用（{response.status_code}）："
                    f"{response.text[:300]}"
                )
            response.raise_for_status()
            data = response.json()
            usage = data.get("usage")
            if usage:
                print(
                    "usage: "
                    f"prompt={usage.get('prompt_tokens')} "
                    f"completion={usage.get('completion_tokens')} "
                    f"total={usage.get('total_tokens')}",
                    file=sys.stderr,
                )
            choice = (data.get("choices") or [{}])[0]
            content = (choice.get("message") or {}).get("content")
            if content and content.strip():
                return content
            raise RuntimeError("DeepSeek 返回了空内容")
        except Exception as error:  # noqa: BLE001
            last_error = error
            print(
                f"[llm] attempt {attempt + 1}/{retries} failed: {error}",
                file=sys.stderr,
            )
            if attempt + 1 < retries:
                time.sleep(8 * (attempt + 1))
    raise RuntimeError(f"DeepSeek 调用失败：{last_error}")


def parse_json_content(content: str) -> dict:
    text = content.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError as error:
        start = text.find("{")
        end = text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start : end + 1])
        raise error
