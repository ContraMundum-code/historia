#!/usr/bin/env python3
"""把宋元学案/明儒学案中与名单人物相关的段落追加到其本传之后。

底本缓存在 /tmp/historia_c/xuean（由 fetch 脚本拉取），每页已是一行一段的纯文本。
只追加，不覆盖；沿用 03_expandCorpus.py 的 expansion.csv，按 hash 去重。
"""

import csv
import hashlib
import importlib.util
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CORPUS = ROOT / "data" / "corpus"
XUEAN = Path("/tmp/historia_c/xuean")
EXPANSION = CORPUS / "expansion.csv"
PERSON_CSV = ROOT / "data" / "dictionaries" / "person.csv"
ALIAS_CSV = ROOT / "data" / "dictionaries" / "alias.csv"

spec = importlib.util.spec_from_file_location("expand", ROOT / "scripts" / "corpus" / "03_expandCorpus.py")
expand = importlib.util.module_from_spec(spec)
spec.loader.exec_module(expand)


def source_of(path: Path):
    stem = path.stem
    if stem.startswith("宋元學案__"):
        rest = stem.split("__", 1)[1]
        return "宋元学案", "宋元学案/" + rest
    if stem.startswith("明儒學案__"):
        return "明儒学案", "明儒学案/" + stem.split("__", 1)[1]
    return None, None


def main() -> int:
    cc_t2s, cc_s2t = expand.load_opencc()
    persons = {r["person_id"]: r for r in csv.DictReader(PERSON_CSV.open(encoding="utf-8-sig"))}
    aliases = list(csv.DictReader(ALIAS_CSV.open(encoding="utf-8-sig")))
    names = expand.build_name_index(persons, aliases, cc_s2t)
    records = list(csv.DictReader(EXPANSION.open(encoding="utf-8-sig"))) if EXPANSION.exists() else []
    done = {(r["person_id"], r["paragraph_hash"]) for r in records}
    new_records = []

    pages = sorted(XUEAN.glob("*.txt"))
    print(f"页面 {len(pages)}")
    for page in pages:
        book, volume = source_of(page)
        if not book:
            continue
        dynasty = "宋" if book == "宋元学案" else "明"
        allowed = {pid for pid, row in persons.items() if row["dynasty"] == dynasty}
        local_names = {s: pid for s, pid in names.items() if pid in allowed}
        pattern = re.compile("|".join(map(re.escape, sorted(local_names, key=len, reverse=True))))
        text = page.read_text(encoding="utf-8")
        # 按人收集候选，再统一截断
        buckets = {}
        for para in expand.iter_paragraphs(text):
            if not (40 <= len(para) <= 600):
                continue
            found = []
            for match in pattern.finditer(para):
                pid = local_names[match.group(0)]
                if pid not in found:
                    found.append(pid)
            if not found:
                continue
            simplified = cc_t2s.convert(para)
            digest = hashlib.md5(simplified.encode("utf-8")).hexdigest()
            for pid in found:
                score = expand.score_paragraph(para, pid, persons, found, cc_s2t)
                buckets.setdefault(pid, {})[digest] = (score, len(para), simplified)
        for pid, cands in buckets.items():
            path = CORPUS / f"{pid}_{persons[pid]['name']}.txt"
            if not path.exists():
                continue
            base = path.read_text(encoding="utf-8")
            seen = expand.existing_hashes(pid, base, records)
            chosen = sorted(cands.items(), key=lambda kv: (-kv[1][0], kv[1][1]))
            added = 0
            total = 0
            for digest, (score, length, simp) in chosen:
                if added >= 60 or total + length > 20000:
                    break
                if digest in seen or (pid, digest) in done:
                    continue
                seen.add(digest)
                with path.open("a", encoding="utf-8") as fh:
                    fh.write(f"\n\n【出处】{volume}\n{simp}")
                new_records.append({
                    "person_id": pid,
                    "name": persons[pid]["name"],
                    "source": book,
                    "volume": volume,
                    "mode": "xuean",
                    "chars": length,
                    "paragraph_hash": digest,
                })
                added += 1
                total += length
            if added:
                print(f"{pid} {persons[pid]['name']} +{added} 段 +{total} 字 {volume}")

    if new_records:
        fields = ["person_id", "name", "source", "volume", "mode", "chars", "paragraph_hash"]
        with EXPANSION.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=fields)
            writer.writeheader()
            writer.writerows(records + new_records)
    print(f"新增 {len(new_records)} 段，{sum(r['chars'] for r in new_records)} 字")
    return 0


if __name__ == "__main__":
    sys.exit(main())
