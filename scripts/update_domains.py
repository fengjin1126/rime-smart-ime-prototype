#!/usr/bin/env python3
"""Update local smart-IME domain TSV files.

The updater is intentionally outside Rime. It can later call a networked AI
extractor, but Rime itself only reads local TSV files.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


HEADER = "# domain\tlabel\ttext\tcode\tcategory\tweight\ttrigger"

COMMON_TERMS = {
    "wangzhe": {
        "王者荣耀": ("wangzherongyao", "game", 3, 1),
        "姬小满": ("jixiaoman", "hero", 3, 1),
        "元流之子": ("yuanliuzhizi", "hero", 3, 1),
        "少司缘": ("shaosiyuan", "hero", 3, 1),
        "空空儿": ("kongkonger", "hero", 3, 1),
        "对抗路": ("duikanglu", "lane", 2, 1),
        "发育路": ("fayulu", "lane", 2, 1),
        "出装": ("chuzhuang", "play", 2, 1),
        "破晓": ("poxiao", "item", 2, 0),
        "影刃": ("yingren", "item", 2, 0),
        "暗影战斧": ("anyingzhanfu", "item", 2, 0),
        "辉月": ("huixue", "item", 2, 0),
        "凝冰之息": ("ningbingzhixi", "item", 2, 0),
        "霸体": ("bati", "mechanic", 2, 0),
        "转线": ("zhuanxian", "mechanic", 2, 0),
        "斩杀线": ("zhanshaxian", "mechanic", 2, 0),
        "削弱": ("xueruo", "patch", 1, 0),
        "增强": ("zengqiang", "patch", 1, 0),
        "重做": ("chongzuo", "patch", 1, 0),
        "赛季": ("saiji", "patch", 1, 0),
        "体验服": ("tiyanfu", "patch", 2, 0),
    },
    "ai": {
        "深度学习": ("shenduxuexi", "term", 3, 1),
        "机器学习": ("jiqixuexi", "term", 3, 1),
        "大语言模型": ("dayuyanmoxing", "term", 3, 1),
        "扩散模型": ("kuosanmoxing", "term", 2, 1),
        "强化学习": ("qianghuaxuexi", "term", 2, 1),
        "注意力机制": ("zhuyilijizhi", "term", 2, 0),
        "嵌入向量": ("qianruxiangliang", "term", 2, 0),
        "检索增强生成": ("jiansuozengqiangshengcheng", "term", 3, 0),
        "微调": ("weitiao", "term", 2, 0),
        "蒸馏": ("zhengliu", "term", 2, 0),
        "上下文窗口": ("shangxiawenchuangkou", "term", 2, 0),
        "多模态": ("duomotai", "term", 2, 0),
        "智能体": ("zhinengti", "term", 2, 0),
        "函数调用": ("hanshudiaoyong", "term", 2, 0),
        "工具调用": ("gongjudiaoyong", "term", 2, 0),
        "向量数据库": ("xiangliangshujuku", "term", 2, 0),
        "重排序模型": ("chongpaixumoxing", "term", 2, 0),
        "提示词工程": ("tishicigongcheng", "term", 2, 0),
        "长上下文": ("changshangxiawen", "term", 2, 0),
        "监督微调": ("jianduweitiao", "term", 2, 0),
        "偏好优化": ("pianhaoyouhua", "term", 2, 0),
    },
}


@dataclass(frozen=True)
class Entry:
    domain: str
    label: str
    text: str
    code: str
    category: str
    weight: int
    trigger: int

    def to_tsv(self) -> str:
        return "\t".join(
            [
                self.domain,
                self.label,
                self.text,
                self.code,
                self.category,
                str(self.weight),
                str(self.trigger),
            ]
        )


def read_existing(path: Path) -> dict[str, Entry]:
    entries: dict[str, Entry] = {}
    if not path.exists():
        return entries
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        cols = line.split("\t")
        if len(cols) != 7:
            continue
        domain, label, text, code, category, weight, trigger = cols
        entries[text] = Entry(domain, label, text, code, category, int(weight), int(trigger))
    return entries


def read_sources(root: Path, source_paths: list[str]) -> str:
    parts: list[str] = []
    for rel_path in source_paths:
        path = root / rel_path
        if path.exists():
            parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


def ai_command_candidates(domain: str, label: str, source_text: str) -> list[Entry]:
    command = os.getenv("SMART_IME_AI_COMMAND")
    if not command:
        return []
    payload = json.dumps({"domain": domain, "label": label, "text": source_text}, ensure_ascii=False)
    result = subprocess.run(command, input=payload, text=True, shell=True, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(
            "SMART_IME_AI_COMMAND failed "
            f"with exit code {result.returncode}: {result.stderr.strip() or result.stdout.strip()}"
        )
    raw_entries = json.loads(result.stdout)
    entries = []
    for item in raw_entries:
        entries.append(
            Entry(
                domain=domain,
                label=label,
                text=item["text"],
                code=item["code"],
                category=item.get("category", "term"),
                weight=int(item.get("weight", 2)),
                trigger=int(item.get("trigger", 0)),
            )
        )
    return entries


def fallback_candidates(domain: str, label: str, source_text: str) -> list[Entry]:
    known = COMMON_TERMS.get(domain, {})
    entries: list[Entry] = []
    for text, (code, category, weight, trigger) in known.items():
        if re.search(re.escape(text), source_text):
            entries.append(Entry(domain, label, text, code, category, weight, trigger))
    return entries


def merge_entries(existing: dict[str, Entry], candidates: list[Entry]) -> list[Entry]:
    merged = dict(existing)
    for entry in candidates:
        old = merged.get(entry.text)
        if old is None:
            merged[entry.text] = entry
        else:
            merged[entry.text] = Entry(
                domain=old.domain,
                label=old.label,
                text=old.text,
                code=old.code,
                category=old.category,
                weight=max(old.weight, entry.weight),
                trigger=max(old.trigger, entry.trigger),
            )
    return sorted(merged.values(), key=lambda e: (e.domain, -e.trigger, -e.weight, e.category, e.text))


def write_tsv(path: Path, entries: list[Entry], dry_run: bool) -> None:
    body = "\n".join([HEADER] + [entry.to_tsv() for entry in entries]) + "\n"
    if dry_run:
        print(f"--- {path} ---")
        print(body)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument("--config", default="updater/domain_sources.json")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = args.root
    config = json.loads((root / args.config).read_text(encoding="utf-8"))

    for spec in config["domains"]:
        domain = spec["domain"]
        label = spec["label"]
        source_text = read_sources(root, spec["sources"])
        existing = read_existing(root / spec["input_tsv"])
        candidates = ai_command_candidates(domain, label, source_text) or fallback_candidates(domain, label, source_text)
        entries = merge_entries(existing, candidates)
        write_tsv(root / spec["output_tsv"], entries, args.dry_run)
        print(f"{domain}: {len(existing)} existing, {len(candidates)} candidates, {len(entries)} merged", file=sys.stderr)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
