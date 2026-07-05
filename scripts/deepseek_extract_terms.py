#!/usr/bin/env python3
"""Extract smart-IME domain terms with DeepSeek.

Input on stdin:
  {"domain": "ai", "label": "AI", "text": "...source text..."}

Output on stdout:
  [{"text": "...", "code": "...", "category": "term", "weight": 2, "trigger": 0}]
"""

from __future__ import annotations

import json
import os
import re
import sys
import urllib.error
import urllib.request
from typing import Any


API_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_MODEL = "deepseek-v4-flash"
MAX_SOURCE_CHARS = 16000

# Local quick-test key. Paste your DeepSeek API key here if you do not want to
# set DEEPSEEK_API_KEY in the shell yet. Keep the quotes.
LOCAL_DEEPSEEK_API_KEY = ""

ALLOWED_CATEGORIES = {
    "ai": ["term", "model", "dataset", "method", "tool", "paper", "company"],
    "wangzhe": ["game", "hero", "item", "lane", "mechanic", "patch", "play", "skin"],
}


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def read_payload() -> dict[str, str]:
    raw = sys.stdin.read()
    if not raw.strip():
        fail("deepseek_extract_terms.py expected a JSON payload on stdin")
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        fail(f"invalid stdin JSON: {exc}")
    for key in ["domain", "label", "text"]:
        if not isinstance(payload.get(key), str):
            fail(f"stdin JSON must include string field: {key}")
    return payload


def system_prompt(domain: str) -> str:
    categories = ", ".join(ALLOWED_CATEGORIES.get(domain, ["term"]))
    return f"""
你是中文输入法的领域词库更新器。请从资料中抽取适合加入输入法词库的中文词条。

必须输出 json，格式必须是：
{{
  "terms": [
    {{
      "text": "智能体",
      "code": "zhinengti",
      "category": "term",
      "weight": 2,
      "trigger": 0
    }}
  ]
}}

规则：
- 只抽取资料中真实出现或非常明确指向的中文词条。
- 不要输出英文缩写、URL、句子、营销文案、过泛词、标点符号。
- text 使用中文原文，2 到 12 个汉字优先。
- code 使用不带声调、不带空格的小写全拼，例如 检索增强生成 -> jiansuozengqiangshengcheng。
- category 只能从这些类别中选择：{categories}。
- weight 取 1 到 3；核心实体/高价值触发词为 3，常用相关词为 2，弱相关为 1。
- trigger 只能是 0 或 1；只有能明确激活该领域的核心词设为 1。
- 最多输出 40 个 terms。
- 输出必须是合法 json，不要 Markdown，不要解释。
""".strip()


def request_deepseek(payload: dict[str, str]) -> dict[str, Any]:
    api_key = os.getenv("DEEPSEEK_API_KEY") or LOCAL_DEEPSEEK_API_KEY
    if not api_key:
        fail("Set DEEPSEEK_API_KEY or paste your key into LOCAL_DEEPSEEK_API_KEY")

    model = os.getenv("DEEPSEEK_MODEL", DEFAULT_MODEL)
    domain = payload["domain"]
    label = payload["label"]
    source_text = payload["text"][:MAX_SOURCE_CHARS]

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt(domain)},
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "domain": domain,
                        "label": label,
                        "source_text": source_text,
                    },
                    ensure_ascii=False,
                ),
            },
        ],
        "response_format": {"type": "json_object"},
        "temperature": 0.1,
        "max_tokens": 3000,
        "stream": False,
        "thinking": {"type": "disabled"},
    }

    req = urllib.request.Request(
        API_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        fail(f"DeepSeek API HTTP {exc.code}: {detail}")
    except urllib.error.URLError as exc:
        fail(f"DeepSeek API request failed: {exc}")


def parse_model_json(response: dict[str, Any]) -> dict[str, Any]:
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        fail(f"unexpected DeepSeek response shape: {exc}")
    if not isinstance(content, str) or not content.strip():
        fail("DeepSeek returned empty content")
    try:
        return json.loads(content)
    except json.JSONDecodeError as exc:
        fail(f"DeepSeek returned invalid JSON content: {exc}\n{content}")


PINYIN_RE = re.compile(r"^[a-z]+$")
TEXT_RE = re.compile(r"^[\u4e00-\u9fffA-Za-z0-9·（）() -]{2,24}$")


def clean_terms(data: dict[str, Any], domain: str) -> list[dict[str, Any]]:
    terms = data.get("terms")
    if not isinstance(terms, list):
        fail("DeepSeek JSON must contain a terms array")

    allowed_categories = set(ALLOWED_CATEGORIES.get(domain, ["term"]))
    seen: set[str] = set()
    cleaned: list[dict[str, Any]] = []

    for item in terms:
        if not isinstance(item, dict):
            continue
        text = str(item.get("text", "")).strip()
        code = str(item.get("code", "")).strip().lower().replace(" ", "")
        category = str(item.get("category", "term")).strip()
        if category not in allowed_categories:
            category = "term" if "term" in allowed_categories else sorted(allowed_categories)[0]
        try:
            weight = int(item.get("weight", 2))
        except (TypeError, ValueError):
            weight = 2
        try:
            trigger = int(item.get("trigger", 0))
        except (TypeError, ValueError):
            trigger = 0

        if text in seen or not TEXT_RE.match(text) or not PINYIN_RE.match(code):
            continue
        seen.add(text)
        cleaned.append(
            {
                "text": text,
                "code": code,
                "category": category,
                "weight": max(1, min(3, weight)),
                "trigger": 1 if trigger else 0,
            }
        )

    return cleaned


def main() -> int:
    payload = read_payload()
    response = request_deepseek(payload)
    model_json = parse_model_json(response)
    terms = clean_terms(model_json, payload["domain"])
    print(json.dumps(terms, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
