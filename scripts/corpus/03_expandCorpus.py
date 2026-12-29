#!/usr/bin/env python3
"""在现有 374 人本传之后追加同朝正史中的相关传记段落。

用途：C 任务需要扩大训练语料，但仍只保留 person.csv 中的 374 人。脚本做两件事：

1. 唐：从另一部正史补该人的本传（旧唐书已有则补新唐书，反之亦然）。
2. 宋/明/唐：扫描本朝正史列传，把提到该人的段落追加到其 TXT 末尾，每段用
   `【出处】书名/卷次` 标记来源。

只追加，不覆盖原文件；`data/corpus/expansion.csv` 记录每条追加块，重跑时按
(person_id, hash) 跳过，避免重复。依赖 OpenCC 做繁转简：

    /tmp/historia_c/venv/bin/python scripts/corpus/03_expandCorpus.py

参数 `--max-paras` 控制每人最多追加多少段，默认 30；`--dry-run` 只统计不写。
"""

import argparse
import collections
import csv
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
SOURCES = ROOT / ".scratch" / "sources"
PERSON_CSV = ROOT / "data" / "dictionaries" / "person.csv"
ALIAS_CSV = ROOT / "data" / "dictionaries" / "alias.csv"
EXPANSION_CSV = CORPUS / "expansion.csv"

HISTORY = {
    "唐": ["舊唐書", "新唐書"],
    "宋": ["宋史"],
    "明": ["明史"],
}
# 只扫列传，跳过本纪、志、表，避免把诏令、职官表当传记
LIEZHUAN = {
    "舊唐書": (1, 200),
    "新唐書": (1, 225),
    "宋史": (1, 496),
    "明史": (1, 332),
}
# 标题、史论、表格不是传记段落
SKIP_PREFIX = ("論曰", "贊曰", "史臣曰", "臣等謹按", "== ", "表格")
RELATION_CUE = re.compile(
    r"[父子兄弟叔侄祖孫妻婿母姊妹]|從學|受業|問學|師事|門人|弟子|友善|交游|"
    r"薦|舉|劾|攻|討|貶|罷|拜|擢|詔|授|遷|除|同|共"
)
HAN = re.compile(r"[\u4e00-\u9fff]")


def load_opencc():
    try:
        from opencc import OpenCC
    except ImportError as exc:
        raise SystemExit("缺少 opencc，请用带 opencc-python-reimplemented 的解释器运行") from exc
    return OpenCC("t2s"), OpenCC("s2t")


def volume_number(volume: str) -> int | None:
    match = re.search(r"卷([0-9]+)$", volume)
    return int(match.group(1)) if match else None


def iter_paragraphs(text: str):
    # 正史 JSON 的段落多以空行分隔；没有空行时退回单行
    text = re.sub(r"(?m)^=+.*?=+\s*$", "", text)
    parts = re.split(r"\n\s*\n", text)
    if len(parts) < 3:
        parts = text.split("\n")
    for raw in parts:
        para = re.sub(r"\s+", "", raw).strip()
        if para and not para.startswith(SKIP_PREFIX):
            yield para


def build_name_index(persons, aliases, cc_s2t):
    """返回 surface -> person_id，只收全名与唯一字号。"""
    surname_names = {row["name"] for row in persons.values()}
    index: dict[str, str] = {}
    for pid, row in persons.items():
        for surface in (row["name"], cc_s2t.convert(row["name"])):
            index.setdefault(surface, pid)
    by_alias = collections.defaultdict(set)
    alias_types = collections.defaultdict(set)
    for row in aliases:
        by_alias[row["alias_name"]].add(row["person_id"])
        alias_types[row["alias_name"]].add(row["alias_type"])
    for alias, pids in by_alias.items():
        if len(pids) != 1 or not (2 <= len(alias) <= 4):
            continue
        pid = next(iter(pids))
        if pid not in persons:
            continue
        if alias_types[alias] & {"字", "号", "别名", "小名", "小字"} == set():
            continue
        if alias in surname_names:
            continue
        index.setdefault(alias, pid)
        index.setdefault(cc_s2t.convert(alias), pid)
    # 反查时同一个 surface 只能对应一个人
    dedup = {}
    for surface, pid in index.items():
        if surface not in dedup:
            dedup[surface] = pid
        elif dedup[surface] != pid:
            dedup.pop(surface, None)
    return dedup


def score_paragraph(para, pid, persons, found, cc_s2t):
    score = 0
    names = (persons[pid]["name"], cc_s2t.convert(persons[pid]["name"]))
    first = min((para.find(name) for name in names if para.find(name) >= 0), default=9999)
    if first < 12:
        score += 3
    if len(found) >= 2:
        score += 2
    if RELATION_CUE.search(para):
        score += 1
    if para.count("、") >= 4:
        score -= 2
    return score


def collect_candidates(persons, names, books, cc_t2s, cc_s2t):
    candidates = collections.defaultdict(dict)
    pattern = re.compile("|".join(map(re.escape, sorted(names, key=len, reverse=True))))
    for book in books:
        path = SOURCES / f"{book}.json"
        if not path.exists():
            print(f"[skip] 缺底本 {path}")
            continue
        lo, hi = LIEZHUAN[book]
        texts = json.loads(path.read_text(encoding="utf-8"))
        for volume, text in texts.items():
            number = volume_number(volume)
            if number is None or not (lo <= number <= hi):
                continue
            for para in iter_paragraphs(text):
                if not (40 <= len(para) <= 500):
                    continue
                found = []
                for match in pattern.finditer(para):
                    pid = names[match.group(0)]
                    if pid not in found:
                        found.append(pid)
                if not found:
                    continue
                simplified = cc_t2s.convert(para)
                digest = hashlib.md5(simplified.encode("utf-8")).hexdigest()
                for pid in found:
                    score = score_paragraph(para, pid, persons, found, cc_s2t)
                    candidates[pid][digest] = (score, len(para), book, volume, simplified)
    return candidates


def select_blocks(candidates, pid, max_paras, max_chars):
    rows = sorted(candidates.get(pid, {}).values(), key=lambda row: (-row[0], row[1]))
    chosen, total = [], 0
    for score, length, book, volume, text in rows:
        if len(chosen) >= max_paras or total + length > max_chars:
            break
        chosen.append((book, volume, text))
        total += length
    return chosen


def existing_hashes(person_id, base_text, records):
    hashes = set()
    for para in iter_paragraphs(base_text):
        hashes.add(hashlib.md5(para.encode("utf-8")).hexdigest())
    for row in records:
        if row["person_id"] == person_id:
            hashes.add(row["paragraph_hash"])
    return hashes


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-paras", type=int, default=30)
    parser.add_argument("--max-chars", type=int, default=8000)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    cc_t2s, cc_s2t = load_opencc()
    persons = {
        row["person_id"]: row
        for row in csv.DictReader(PERSON_CSV.open(encoding="utf-8-sig"))
    }
    aliases = list(csv.DictReader(ALIAS_CSV.open(encoding="utf-8-sig")))
    names = build_name_index(persons, aliases, cc_s2t)
    print(f"人物 {len(persons)}，可匹配名称 {len(names)}")

    records = []
    if EXPANSION_CSV.exists():
        records = list(csv.DictReader(EXPANSION_CSV.open(encoding="utf-8-sig")))
    done = {(row["person_id"], row["paragraph_hash"]) for row in records}

    # 唐：先补另一部正史的本传
    spec = importlib.util.spec_from_file_location("extract", ROOT / "scripts" / "corpus" / "02_extractBiographies.py")
    extract = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(extract)
    tang_raw = {book: json.loads((SOURCES / f"{book}.json").read_text(encoding="utf-8"))
                for book in HISTORY["唐"] if (SOURCES / f"{book}.json").exists()}
    tang_built = {book: extract.build_index(texts) for book, texts in tang_raw.items()}
    manifest_book = {}
    manifest_path = CORPUS / "manifest.csv"
    if manifest_path.exists():
        for row in csv.DictReader(manifest_path.open(encoding="utf-8-sig")):
            manifest_book[row["person_id"]] = row.get("book", "")

    new_records = []
    by_dynasty = collections.defaultdict(list)
    for pid, row in persons.items():
        by_dynasty[row["dynasty"]].append(pid)

    for dynasty, pids in by_dynasty.items():
        books = HISTORY.get(dynasty, [])
        if not books:
            continue
        candidate_pool = collect_candidates(
            {pid: persons[pid] for pid in pids},
            {surface: pid for surface, pid in names.items() if pid in set(pids)},
            books, cc_t2s, cc_s2t,
        )
        for pid in pids:
            row = persons[pid]
            path = CORPUS / f"{pid}_{row['name']}.txt"
            if not path.exists():
                continue
            base = path.read_text(encoding="utf-8")
            seen = existing_hashes(pid, base, records)
            blocks = []
            for book, volume, text in select_blocks(candidate_pool, pid, args.max_paras, args.max_chars):
                digest = hashlib.md5(text.encode("utf-8")).hexdigest()
                if digest in seen or (pid, digest) in done:
                    continue
                seen.add(digest)
                blocks.append((book, volume, text, digest, "mention"))
            # 唐：补另一部正史本传，优先级最高
            if dynasty == "唐":
                current_book = manifest_book.get(pid, "")
                for book in books:
                    if not current_book or book == current_book:
                        continue
                    result = extract.locate(*tang_built[book], tang_raw[book], cc_s2t.convert(row["name"]))
                    if not result:
                        continue
                    mode, volume, body = result
                    text = cc_t2s.convert(body.strip())
                    if len(text) < 40:
                        continue
                    digest = hashlib.md5(text.encode("utf-8")).hexdigest()
                    if digest in seen or (pid, digest) in done:
                        continue
                    seen.add(digest)
                    blocks.insert(0, (book, volume, text, digest, "complement"))
                    break
            if not blocks:
                continue
            addition = "".join(f"\n\n【出处】{book}/{volume.split('/')[-1]}\n{text}" for book, volume, text, _, _ in blocks)
            if not args.dry_run:
                path.write_text(base.rstrip() + addition, encoding="utf-8")
            for book, volume, text, digest, mode in blocks:
                new_records.append({
                    "person_id": pid,
                    "name": row["name"],
                    "source": book,
                    "volume": volume,
                    "mode": mode,
                    "chars": len(text),
                    "paragraph_hash": digest,
                })
            print(f"{pid} {row['name']} +{len(blocks)} 块 +{sum(len(x[2]) for x in blocks)} 字")

    if not args.dry_run and new_records:
        fieldnames = ["person_id", "name", "source", "volume", "mode", "chars", "paragraph_hash"]
        with EXPANSION_CSV.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(records + new_records)
    print(f"新增 {len(new_records)} 块，总追加 {sum(r['chars'] for r in new_records)} 字")
    return 0


if __name__ == "__main__":
    sys.exit(main())
