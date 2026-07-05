#!/usr/bin/env python3
"""Discover public source snippets for smart-IME domain updates.

This script does not update TSV lexicons directly. It writes auditable source
snapshots under updater/sources/*.web.txt, which update_domains.py can later
feed into an extractor.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any


DEEPSEEK_API_URL = "https://api.deepseek.com/chat/completions"
DEFAULT_DEEPSEEK_MODEL = "deepseek-v4-flash"

# Keep this empty by default. If you temporarily pasted a key into
# deepseek_extract_terms.py, prefer moving it to DEEPSEEK_API_KEY later.
LOCAL_DEEPSEEK_API_KEY = ""

try:
    from deepseek_extract_terms import LOCAL_DEEPSEEK_API_KEY as EXTRACTOR_LOCAL_DEEPSEEK_API_KEY
except Exception:
    EXTRACTOR_LOCAL_DEEPSEEK_API_KEY = ""

DEFAULT_QUERIES = {
    "wangzhe": [
        "王者荣耀 体验服 更新 英雄 装备",
        "王者荣耀 版本更新 新英雄 装备 调整",
        "王者荣耀 英雄 调整 出装 机制",
    ],
    "ai": [
        "人工智能 大语言模型 智能体 检索增强生成 最新",
        "机器学习 深度学习 多模态 长上下文 最新术语",
        "AI 论文 热词 智能体 向量数据库 重排序模型",
    ],
}


@dataclass
class SearchResult:
    title: str
    url: str
    snippet: str


def fail(message: str, code: int = 1) -> None:
    print(message, file=sys.stderr)
    raise SystemExit(code)


def http_get(url: str, headers: dict[str, str] | None = None) -> str:
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "smart-ime-updater/0.1",
            **(headers or {}),
        },
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read().decode("utf-8", errors="replace")


class DuckDuckGoHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[SearchResult] = []
        self._in_title = False
        self._in_snippet = False
        self._title_parts: list[str] = []
        self._snippet_parts: list[str] = []
        self._current_url = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attrs_dict = dict(attrs)
        classes = attrs_dict.get("class", "")
        if tag == "a" and "result__a" in classes:
            self._in_title = True
            self._title_parts = []
            self._snippet_parts = []
            self._current_url = attrs_dict.get("href", "") or ""
        elif "result__snippet" in classes:
            self._in_snippet = True
            self._snippet_parts = []

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title_parts.append(data)
        if self._in_snippet:
            self._snippet_parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._in_title:
            self._in_title = False
        elif self._in_snippet:
            self._in_snippet = False
            title = clean_text("".join(self._title_parts))
            snippet = clean_text("".join(self._snippet_parts))
            url = clean_duckduckgo_url(self._current_url)
            if title and url:
                self.results.append(SearchResult(title=title, url=url, snippet=snippet))


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value)).strip()


def clean_duckduckgo_url(url: str) -> str:
    if not url:
        return ""
    parsed = urllib.parse.urlparse(html.unescape(url))
    query = urllib.parse.parse_qs(parsed.query)
    if "uddg" in query:
        return query["uddg"][0]
    return html.unescape(url)


def duckduckgo_search(query: str, limit: int) -> list[SearchResult]:
    url = "https://html.duckduckgo.com/html/?" + urllib.parse.urlencode({"q": query})
    parser = DuckDuckGoHTMLParser()
    parser.feed(http_get(url))
    return parser.results[:limit]


def brave_search(query: str, limit: int) -> list[SearchResult]:
    api_key = os.getenv("BRAVE_SEARCH_API_KEY")
    if not api_key:
        return []
    url = "https://api.search.brave.com/res/v1/web/search?" + urllib.parse.urlencode(
        {"q": query, "count": min(limit, 10)}
    )
    raw = http_get(url, {"Accept": "application/json", "X-Subscription-Token": api_key})
    data = json.loads(raw)
    results = []
    for item in data.get("web", {}).get("results", [])[:limit]:
        results.append(
            SearchResult(
                title=clean_text(item.get("title", "")),
                url=item.get("url", ""),
                snippet=clean_text(item.get("description", "")),
            )
        )
    return results


def tavily_search(query: str, limit: int) -> list[SearchResult]:
    api_key = os.getenv("TAVILY_API_KEY")
    if not api_key:
        return []
    body = {
        "api_key": api_key,
        "query": query,
        "search_depth": "basic",
        "max_results": min(limit, 10),
        "include_answer": False,
        "include_raw_content": False,
    }
    request = urllib.request.Request(
        "https://api.tavily.com/search",
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        data = json.loads(response.read().decode("utf-8"))
    results = []
    for item in data.get("results", [])[:limit]:
        results.append(
            SearchResult(
                title=clean_text(item.get("title", "")),
                url=item.get("url", ""),
                snippet=clean_text(item.get("content", "")),
            )
        )
    return results


def bing_rss_search(query: str, limit: int) -> list[SearchResult]:
    url = "https://www.bing.com/search?" + urllib.parse.urlencode(
        {"format": "rss", "q": query, "setlang": "zh-Hans", "mkt": "zh-CN"}
    )
    root = ET.fromstring(http_get(url))
    results = []
    for item in root.findall("./channel/item")[:limit]:
        title = clean_text(item.findtext("title") or "")
        link = clean_text(item.findtext("link") or "")
        snippet = clean_text(item.findtext("description") or "")
        if title and link:
            results.append(SearchResult(title=title, url=link, snippet=snippet))
    return results


def deepseek_json(messages: list[dict[str, str]], max_tokens: int = 1200) -> dict[str, Any] | None:
    api_key = os.getenv("DEEPSEEK_API_KEY") or LOCAL_DEEPSEEK_API_KEY or EXTRACTOR_LOCAL_DEEPSEEK_API_KEY
    if not api_key:
        return None

    body = {
        "model": os.getenv("DEEPSEEK_MODEL", DEFAULT_DEEPSEEK_MODEL),
        "messages": messages,
        "response_format": {"type": "json_object"},
        "temperature": 0.2,
        "max_tokens": max_tokens,
        "stream": False,
        "thinking": {"type": "disabled"},
    }
    request = urllib.request.Request(
        DEEPSEEK_API_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        payload = json.loads(response.read().decode("utf-8"))
    content = payload["choices"][0]["message"]["content"]
    return json.loads(content)


def ai_queries(domain: str, label: str, existing_terms: list[str], strategy: dict[str, Any]) -> list[str]:
    hint = strategy.get("search_hint") or "优先搜索能发现新词、术语、版本变化或社区热词的来源。"
    seed_queries = [clean_text(str(q)) for q in strategy.get("seed_queries", []) if clean_text(str(q))]
    data = deepseek_json(
        [
            {
                "role": "system",
                "content": (
                    "你是输入法词库 updater 的搜索规划器。"
                    "请为指定领域生成 3 到 5 个中文网页搜索 query，用于发现最新领域词汇来源。"
                    "query 必须具体，避免过宽泛词。输出 JSON：{\"queries\":[\"...\"]}。不要解释。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {
                        "domain": domain,
                        "label": label,
                        "existing_terms": existing_terms[:30],
                        "search_hint": hint,
                        "seed_queries": seed_queries,
                        "preferred_sites": strategy.get("preferred_sites", []),
                        "blocked_sites": strategy.get("blocked_sites", []),
                    },
                    ensure_ascii=False,
                ),
            },
        ]
    )
    if not data:
        return seed_queries or DEFAULT_QUERIES.get(domain, [f"{label} 最新 术语 热词"])
    queries = data.get("queries", [])
    if not isinstance(queries, list):
        return seed_queries or DEFAULT_QUERIES.get(domain, [f"{label} 最新 术语 热词"])
    cleaned = [clean_text(str(q)) for q in queries if clean_text(str(q))]
    return cleaned[:5] or seed_queries or DEFAULT_QUERIES.get(domain, [f"{label} 最新 术语 热词"])


def expand_queries(queries: list[str], strategy: dict[str, Any], max_queries: int = 12) -> list[str]:
    expanded: list[str] = []
    preferred_sites = [clean_text(str(site)) for site in strategy.get("preferred_sites", []) if clean_text(str(site))]
    for query in queries:
        expanded.append(query)
        for site in preferred_sites[:3]:
            expanded.append(f"{query} site:{site}")
    seen: set[str] = set()
    deduped = []
    for query in expanded:
        if query not in seen:
            seen.add(query)
            deduped.append(query)
    return deduped[:max_queries]


def ai_filter_results(domain: str, label: str, results: list[SearchResult]) -> list[SearchResult]:
    if not results:
        return []
    payload = [
        {"index": index, "title": result.title, "url": result.url, "snippet": result.snippet}
        for index, result in enumerate(results, start=1)
    ]
    data = deepseek_json(
        [
            {
                "role": "system",
                "content": (
                    "你是输入法词库 updater 的来源筛选器。"
                    "请从搜索结果中保留真正有助于发现领域新词、术语、版本词、实体名的来源。"
                    "过滤词典释义、泛义百科、下载页、无关娱乐页、重复页。"
                    "输出 JSON：{\"keep\":[1,2,3]}。最多保留 12 个。不要解释。"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(
                    {"domain": domain, "label": label, "results": payload},
                    ensure_ascii=False,
                ),
            },
        ],
        max_tokens=600,
    )
    if not data:
        return results
    keep = data.get("keep", [])
    if not isinstance(keep, list):
        return results
    keep_indexes = {int(item) for item in keep if str(item).isdigit()}
    filtered = [result for index, result in enumerate(results, start=1) if index in keep_indexes]
    return filtered or results


def read_existing_terms(root: Path, rel_path: str) -> list[str]:
    path = root / rel_path
    if not path.exists():
        return []
    terms = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) >= 3:
            terms.append(cols[2])
    return terms


def host_matches(url: str, patterns: list[str]) -> bool:
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(pattern.lower() in host for pattern in patterns)


def apply_domain_strategy(results: list[SearchResult], strategy: dict[str, Any]) -> list[SearchResult]:
    blocked = [clean_text(str(site)) for site in strategy.get("blocked_sites", []) if clean_text(str(site))]
    preferred = [clean_text(str(site)) for site in strategy.get("preferred_sites", []) if clean_text(str(site))]
    allowed = [result for result in results if not host_matches(result.url, blocked)]
    return sorted(allowed, key=lambda result: 0 if host_matches(result.url, preferred) else 1)


def search(query: str, provider: str, limit: int) -> list[SearchResult]:
    if provider == "tavily":
        return tavily_search(query, limit)
    if provider == "brave":
        return brave_search(query, limit)
    if provider == "duckduckgo":
        return duckduckgo_search(query, limit)
    if provider == "bing-rss":
        return bing_rss_search(query, limit)
    if provider == "auto":
        return tavily_search(query, limit) or brave_search(query, limit) or bing_rss_search(query, limit)
    fail(f"unknown search provider: {provider}")
    return []


def write_snapshot(path: Path, domain: str, label: str, queries: list[str], results: list[SearchResult]) -> None:
    lines = [
        f"# domain: {domain}",
        f"# label: {label}",
        "# generated_by: discover_sources.py",
        "",
    ]
    for query in queries:
        lines.append(f"## query: {query}")
    lines.append("")
    for index, result in enumerate(results, start=1):
        lines.extend(
            [
                f"### result {index}",
                f"title: {result.title}",
                f"url: {result.url}",
                f"snippet: {result.snippet}",
                "",
            ]
        )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--config", default="updater/domain_sources.json")
    parser.add_argument("--provider", choices=["auto", "duckduckgo", "bing-rss", "brave", "tavily"], default="auto")
    parser.add_argument("--results-per-query", type=int, default=5)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = args.root
    config = json.loads((root / args.config).read_text(encoding="utf-8"))
    for spec in config["domains"]:
        domain = spec["domain"]
        label = spec["label"]
        strategy = spec.get("search_strategy", {})
        existing_terms = read_existing_terms(root, spec["input_tsv"])
        queries = expand_queries(ai_queries(domain, label, existing_terms, strategy), strategy)
        seen_urls: set[str] = set()
        results: list[SearchResult] = []
        for query in queries:
            try:
                for result in search(query, args.provider, args.results_per_query):
                    if result.url and result.url not in seen_urls:
                        seen_urls.add(result.url)
                        results.append(result)
            except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError) as exc:
                print(f"{domain}: search failed for {query!r}: {exc}", file=sys.stderr)
        results = apply_domain_strategy(ai_filter_results(domain, label, results), strategy)
        output = root / "updater" / "sources" / f"{domain}.web.txt"
        if args.dry_run:
            print(f"--- {output} ---")
            for result in results[:10]:
                print(f"{result.title}\n{result.url}\n{result.snippet}\n")
        else:
            write_snapshot(output, domain, label, queries, results)
        print(f"{domain}: {len(queries)} queries, {len(results)} results", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
