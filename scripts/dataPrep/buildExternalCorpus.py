#!/usr/bin/env python3
"""Build an external NER + relation-classification corpus from public sources.

Sources (cloned outside the repo):
  C-CLUE   https://github.com/jizijing/C-CLUE
  CHisIEC  https://github.com/tangxuemei1995/CHisIEC
  SLCoLM   https://github.com/tangxuemei1995/SLCoLM

Outputs are written under modelTraining/data/ and use simplified Chinese.
"""
import argparse
import csv
import hashlib
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from opencc import OpenCC

CC = OpenCC("t2s")
LABELS = ["无关系", "合作", "对立", "师生", "家族", "朋友", "君臣"]

# C-CLUE PER-PER predicates that have a defensible mapping into the 7-class scheme.
CCLUE_MAP = {
    "朋友": "朋友",
    "父": "家族", "子": "家族", "兄": "家族", "弟": "家族",
    "杀": "对立",
}
# CHisIEC mappings. 上下级 is kept only when the superior looks like a ruler.
CHIS_MAP = {
    "同僚": "合作", "政治奥援": "合作",
    "敌对攻伐": "对立",
    "父母": "家族", "兄弟": "家族",
    "上下级": "君臣",
}
TYPE_MAP = {
    "PER": "PER", "LOC": "LOC", "JOB": "OFI", "OFI": "OFI",
    "ORG": "ORG", "GPE": "ORG", "BOO": "BOOK", "BOOK": "BOOK",
    "TIME": "TIME", "WAR": None,
}
COLLECTIVE_RE = re.compile(r"(人|军|兵|众|族|部|国|朝|州|县|城|镇|路|府|司)$")
EMPEROR_RE = re.compile(
    r"^(太|高|世|中|玄|肃|代|德|顺|宪|穆|敬|文|武|宣|懿|僖|昭|哀|炀|孝|光武|"
    r"明|章|和|殇|安|冲|质|桓|灵|献|少|废|末|成|元|平|怀|愍|闵|简|景|庄|"
    r"烈|惠|襄|康|定|靖|恭|端|显|宁|理|度|威|神|圣|仁|英|道|天|建|绍|隆|"
    r"永|正|至|泰|延|开)(帝|宗|祖|皇)$"
)
EMPEROR_EXTRA = {"上", "天子", "皇帝", "太后", "皇后"}


def conv(text: str) -> str:
    return CC.convert(text)


def span_in_text(cs: str, span: str, approx: int) -> tuple[int, int] | None:
    """Find a converted span near its original offset (conversion may shift chars)."""
    if not span:
        return None
    candidates = []
    start = 0
    while True:
        pos = cs.find(span, start)
        if pos < 0:
            break
        candidates.append(pos)
        start = pos + 1
    if not candidates:
        return None
    pos = min(candidates, key=lambda p: abs(p - approx))
    return pos, pos + len(span)


def is_ruler(name: str) -> bool:
    return bool(EMPEROR_RE.match(name)) or name in EMPEROR_EXTRA


def clean_name(name: str) -> bool:
    if not name or len(name) > 8:
        return False
    if COLLECTIVE_RE.search(name):
        return False
    return True


# ---------------------------------------------------------------- NER
def parse_bio(tokens: list[str], tags: list[str]) -> list[dict]:
    ents, cur = [], None
    for i, tag in enumerate(tags):
        if tag == "O":
            if cur:
                ents.append(cur)
                cur = None
            continue
        try:
            prefix, typ = tag.split("-", 1)
        except ValueError:
            continue
        if prefix == "B" or cur is None:
            if cur:
                ents.append(cur)
            cur = {"start": i, "end": i + 1, "type": typ}
        else:
            cur["end"] = i + 1
    if cur:
        ents.append(cur)
    return ents


def parse_bmes(chars: list[str], tags: list[str]) -> list[dict]:
    ents, cur = [], None
    for i, tag in enumerate(tags):
        if tag == "O":
            if cur:
                ents.append(cur)
                cur = None
            continue
        try:
            prefix, typ = tag.split("-", 1)
        except ValueError:
            continue
        if prefix in ("B", "S"):
            if cur:
                ents.append(cur)
            cur = {"start": i, "end": i + 1, "type": typ}
            if prefix == "S":
                ents.append(cur)
                cur = None
        elif prefix in ("I", "E") and cur:
            cur["end"] = i + 1
            if prefix == "E":
                ents.append(cur)
                cur = None
    if cur:
        ents.append(cur)
    return ents


def finalize_ner(text: str, ents: list[dict], source: str, split: str) -> dict | None:
    cs = conv(text)
    out = []
    for e in ents:
        typ = TYPE_MAP.get(e["type"])
        if not typ:
            continue
        raw = text[e["start"]:e["end"]]
        span = conv(raw)
        loc = span_in_text(cs, span, e["start"])
        if not loc:
            continue
        st, en = loc
        out.append({"start": st, "end": en, "type": typ, "span": cs[st:en]})
    if not out:
        return None
    return {"text": cs, "entities": out, "source": source, "split": split}


def build_cclue_ner(root: Path) -> list[dict]:
    specs = [
        ("train", "data_ner/source.txt", "data_ner/target.txt"),
        ("dev", "data_ner/dev.txt", "data_ner/dev-label.txt"),
        ("test", "data_ner/test1.txt", "data_ner/test_tgt.txt"),
    ]
    rows, bad = [], 0
    for split, sf, tf in specs:
        for sl, tl in zip((root / sf).open(encoding="utf-8"), (root / tf).open(encoding="utf-8")):
            toks, tags = sl.split(), tl.split()
            if len(toks) != len(tags):
                bad += 1
                continue
            text = "".join(toks)
            rec = finalize_ner(text, parse_bio(toks, tags), "C-CLUE", split)
            if rec:
                rows.append(rec)
    print(f"C-CLUE NER: {len(rows)} docs, skipped {bad} misaligned")
    return rows


def build_chisie_ner(root: Path) -> list[dict]:
    rows, bad = [], 0
    for split in ("train", "dev", "test"):
        chars, tags = [], []

        def flush():
            nonlocal chars, tags, bad
            if not chars:
                return
            rec = finalize_ner("".join(chars), parse_bmes(chars, tags), "CHisIEC", split)
            if rec:
                rows.append(rec)
            else:
                bad += 1
            chars, tags = [], []

        for line in (root / f"data/ner/{split}.txt").open(encoding="utf-8"):
            line = line.rstrip("\n")
            if not line:
                flush()
                continue
            parts = line.split("\t")
            if len(parts) != 2:
                bad += 1
                continue
            chars.append(parts[0])
            tags.append(parts[1])
        flush()
    print(f"CHisIEC NER: {len(rows)} docs, skipped {bad}")
    return rows


def build_sloclm_ner(root: Path) -> list[dict]:
    files = {"train": "chisre_train.json", "dev": "chisre_train_dev.json", "test": "chisre_test.json"}
    rows, bad, seen = [], 0, set()
    for split, name in files.items():
        for x in json.load((root / "chisre" / name).open(encoding="utf-8")):
            text = x["tokens"]
            if text in seen:
                continue
            seen.add(text)
            ents = []
            for e in x.get("entities", []):
                st = e.get("start", e.get("strat"))
                en = e.get("end")
                if st is None or en is None or not (0 <= st < en <= len(text)):
                    bad += 1
                    continue
                ents.append({"start": st, "end": en, "type": e["type"]})
            rec = finalize_ner(text, ents, "SLCoLM", split)
            if rec:
                rows.append(rec)
            else:
                bad += 1
    print(f"SLCoLM NER: {len(rows)} docs, skipped {bad}")
    return rows


def dedupe_ner(rows: list[dict]) -> list[dict]:
    """One text appears once, in the split of its first (highest-priority) source."""
    seen, out = set(), []
    for r in rows:
        if r["text"] in seen:
            continue
        seen.add(r["text"])
        out.append(r)
    for split in ("train", "dev", "test"):
        print(f"  NER {split}: {sum(1 for r in out if r['split'] == split)} docs")
    return out


# ---------------------------------------------------------------- RE
def locate_pair(text: str, a: str, b: str) -> tuple[int, int] | None:
    if a == b or a in b or b in a:
        return None
    ia, ib = text.find(a), text.find(b)
    if ia < 0 or ib < 0:
        return None
    if text.count(a) != 1 or text.count(b) != 1:
        return None
    if not (ia + len(a) <= ib or ib + len(b) <= ia):
        return None
    return ia, ib


def locate_friend(text: str, a: str, b: str) -> tuple[int, int] | None:
    """Relax uniqueness for 朋友: require both mentions near a friendship cue."""
    for m in re.finditer(r"相善|善|友|故人|侣|亲厚|莫逆|相得", text):
        lo, hi = max(0, m.start() - 50), min(len(text), m.end() + 50)
        ia = text.find(a, lo, hi)
        ib = text.find(b, lo, hi)
        if ia < 0 or ib < 0:
            continue
        if not (ia + len(a) <= ib or ib + len(b) <= ia):
            continue
        return ia, ib
    return None


def build_cclue_re(root: Path):
    rows, skipped = [], Counter()
    for split in ("train", "dev", "test"):
        for line_no, line in enumerate((root / f"raw_data_guwen/{split}_data.json").open(encoding="utf-8"), 1):
            r = json.loads(line)
            s = r["spo_list"]
            pred = s["predicate"]
            if s["subject_type"] != "PER" or s["object_type"] != "PER":
                continue
            if pred not in CCLUE_MAP:
                continue
            text, a, b = r["text"], s["subject"], s["object"]
            if not (clean_name(a) and clean_name(b)) or a == b or a in b or b in a:
                skipped["name"] += 1
                continue
            loc = locate_friend(text, a, b) if pred == "朋友" else locate_pair(text, a, b)
            if not loc:
                skipped["ambiguous"] += 1
                continue
            ia, ib = loc
            if ia > ib:
                a, b, ia, ib = b, a, ib, ia
            rows.append({
                "text": conv(text), "person_a": conv(a), "person_b": conv(b),
                "relation_type": CCLUE_MAP[pred], "evidence": f"predicate={pred}",
                "source": "C-CLUE", "source_id": f"{split}:{line_no}", "split": split,
                "quality": "high" if pred in ("父", "子", "兄", "弟", "杀") else "medium",
            })
    print(f"C-CLUE RE: {len(rows)} rows, skipped {dict(skipped)}")
    return rows


def build_chisie_re(root: Path):
    files = {"train": "coling_train.json", "dev": "coling_train_dev.json", "test": "coling_test.json"}
    pos, neg, bad = [], [], Counter()
    seen_pos, seen_neg = set(), set()
    for split, name in files.items():
        for idx, x in enumerate(json.load((root / "data/re" / name).open(encoding="utf-8"))):
            text, ents = x["tokens"], x["entities"]
            per = [i for i, e in enumerate(ents) if e["type"] == "PER"
                   and 0 <= e.get("start", -1) < e.get("end", -1) <= len(text)]
            if len(per) < 2:
                continue
            pair_any = defaultdict(set)
            pair_lab = defaultdict(set)
            pair_dir = {}
            for rel in x.get("relations", []):
                h, t = rel["head"], rel["tail"]
                typ = rel["type"]
                if h not in per or t not in per or h == t:
                    continue
                eh, et = ents[h], ents[t]
                if eh["span"] == et["span"] or eh["span"] in et["span"] or et["span"] in eh["span"]:
                    bad["contain"] += 1
                    continue
                key = tuple(sorted((h, t)))
                pair_any[key].add(typ)
                if typ not in CHIS_MAP:
                    continue
                lab = CHIS_MAP[typ]
                if lab == "君臣":
                    if not is_ruler(eh["span"]):
                        bad["non_ruler"] += 1
                        continue
                    pair_dir[key] = (h, t)  # head=superior, tail=subordinate
                pair_lab[key].add(lab)

            for key, labs in pair_lab.items():
                if len(labs) > 1:
                    bad["conflict"] += 1
                    continue
                lab = next(iter(labs))
                h, t = key
                if lab == "君臣" and key in pair_dir:
                    h, t = pair_dir[key]
                elif ents[h]["start"] > ents[t]["start"]:
                    h, t = t, h
                eh, et = ents[h], ents[t]
                dedupe_key = (text, eh["start"], eh["end"], et["start"], et["end"])
                if dedupe_key in seen_pos:
                    continue
                seen_pos.add(dedupe_key)
                pos.append({
                    "text": conv(text), "person_a": conv(eh["span"]), "person_b": conv(et["span"]),
                    "relation_type": lab, "evidence": f"predicate={','.join(sorted(pair_any[key]))}",
                    "source": "CHisIEC", "source_id": f"{split}:{idx}", "split": split,
                    "quality": "medium" if ({"政治奥援", "兄弟"} & pair_any[key]) else "high",
                })

            for ii in range(len(per)):
                for jj in range(ii + 1, len(per)):
                    h, t = per[ii], per[jj]
                    key = tuple(sorted((h, t)))
                    if pair_any.get(key):
                        continue
                    eh, et = ents[h], ents[t]
                    if eh["span"] == et["span"] or eh["span"] in et["span"] or et["span"] in eh["span"]:
                        continue
                    if eh["start"] > et["start"]:
                        h, t = t, h
                        eh, et = et, eh
                    dedupe_key = (text, eh["start"], eh["end"], et["start"], et["end"])
                    if dedupe_key in seen_neg:
                        continue
                    seen_neg.add(dedupe_key)
                    neg.append({
                        "text": conv(text), "person_a": conv(eh["span"]), "person_b": conv(et["span"]),
                        "relation_type": "无关系", "evidence": "",
                        "source": "CHisIEC", "source_id": f"{split}:{idx}", "split": split,
                        "quality": "high",
                    })
    print(f"CHisIEC RE: {len(pos)} positive, {len(neg)} negative, skipped {dict(bad)}")
    return pos, neg


def build_qsl_negatives(root: Path) -> list[dict]:
    """QSL's 其他共现关系 person-person pairs are used as extra negatives.

    The label is a catch-all, so these are marked medium quality.  The source has
    train/test only; no dev split is invented.
    """
    rows, seen = [], set()
    for split, name in (("train", "train_data.json"), ("test", "test_data.json")):
        for idx, line in enumerate((root / "dataset/QSL-Corpus" / name).open(encoding="utf-8"), 1):
            line = line.strip()
            if not line:
                continue
            x = json.loads(line)
            spo = x.get("spo_list")
            if isinstance(spo, dict):
                spo = [spo]
            if not isinstance(spo, list):
                continue
            for s in spo:
                if not isinstance(s, dict):
                    continue
                if s.get("predicate") != "其他共现关系":
                    continue
                if s.get("subject_type") != "peop" or s.get("object_type") != "peop":
                    continue
                text, a, b = x["text"], s.get("subject", ""), s.get("object", "")
                if not (clean_name(a) and clean_name(b)) or a == b or a in b or b in a:
                    continue
                if len(text) > 250 or text.count("、") > 4:
                    continue
                loc = locate_pair(text, a, b)
                if not loc:
                    continue
                ia, ib = loc
                if ia > ib:
                    a, b, ia, ib = b, a, ib, ia
                key = (text, frozenset((a, b)))
                if key in seen:
                    continue
                seen.add(key)
                rows.append({
                    "text": conv(text), "person_a": conv(a), "person_b": conv(b),
                    "relation_type": "无关系", "evidence": "predicate=其他共现关系",
                    "source": "QSL-Corpus", "source_id": f"{split}:{idx}", "split": split,
                    "quality": "medium",
                })
    rng = random.Random(42)
    train = [r for r in rows if r["split"] == "train"]
    test = [r for r in rows if r["split"] == "test"]
    rng.shuffle(train); rng.shuffle(test)
    out = train[:2000] + test[:300]
    print(f"QSL-Corpus negatives: {len(rows)} found, {len(out)} kept")
    return out


def build_qsl_teacher(root: Path) -> list[dict]:
    """The only explicit 师生 relation in the public QSL-Corpus."""
    out = []
    for split, name in (("train", "train_data.json"), ("test", "test_data.json")):
        for idx, line in enumerate((root / "dataset/QSL-Corpus" / name).open(encoding="utf-8"), 1):
            line = line.strip()
            if not line:
                continue
            x = json.loads(line)
            spo = x.get("spo_list")
            spo = [spo] if isinstance(spo, dict) else spo
            if not isinstance(spo, list):
                continue
            for s in spo:
                if not isinstance(s, dict) or s.get("predicate") != "师生":
                    continue
                if s.get("subject_type") != "peop" or s.get("object_type") != "peop":
                    continue
                text, a, b = x["text"], s.get("subject", ""), s.get("object", "")
                loc = locate_pair(text, a, b)
                if not loc:
                    continue
                out.append({
                    "text": conv(text), "person_a": conv(a), "person_b": conv(b),
                    "relation_type": "师生", "evidence": "predicate=师生",
                    "source": "QSL-Corpus", "source_id": f"{split}:{idx}", "split": split,
                    "quality": "medium",
                })
    print(f"QSL-Corpus 师生: {len(out)}")
    return out


def merge_relations(rows: list[dict]) -> list[dict]:
    """One (text, pair) appears once; conflicting labels are dropped."""
    by_pair = {}
    for r in rows:
        key = (r["text"], frozenset((r["person_a"], r["person_b"])))
        if key not in by_pair:
            by_pair[key] = r
        elif by_pair[key] is not None and by_pair[key]["relation_type"] != r["relation_type"]:
            by_pair[key] = None
    out = [r for r in by_pair.values() if r]
    out.sort(key=lambda r: (r["split"] != "train", r["split"], r["source"], r["source_id"]))
    return out


def write_jsonl(path: Path, rows: list[dict]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def write_csv(path: Path, rows: list[dict], fields: list[str]):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cclue", type=Path, required=True)
    ap.add_argument("--chisie", type=Path, required=True)
    ap.add_argument("--slocm-dir", type=Path, required=True)
    ap.add_argument("--qsl", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    ner_rows = []
    ner_rows += build_cclue_ner(args.cclue)
    ner_rows += build_chisie_ner(args.chisie)
    ner_rows += build_sloclm_ner(args.slocm_dir)
    ner_rows = dedupe_ner(ner_rows)
    for r in ner_rows:
        digest = hashlib.sha1((r["source"] + "\n" + r["text"]).encode("utf-8")).hexdigest()[:10]
        r["id"] = f"NER-{r['source'].replace('-', '')[:3].upper()}-{digest}"
    for split in ("train", "dev", "test"):
        write_jsonl(args.out / split / "ner.jsonl", [r for r in ner_rows if r["split"] == split])

    cclue_re = build_cclue_re(args.cclue)
    pos, neg = build_chisie_re(args.chisie)
    qsl_neg = build_qsl_negatives(args.qsl)
    qsl_teacher = build_qsl_teacher(args.qsl)
    rel_rows = merge_relations(cclue_re + pos + neg + qsl_neg + qsl_teacher)
    fields = ["segment_id", "text", "person_a", "person_b", "relation_type", "evidence",
              "document_volume", "source", "source_id", "quality", "split"]
    priority = {"test": 3, "dev": 2, "train": 1}
    text_split = {}
    for r in rel_rows:
        if r["text"] not in text_split or priority[r["split"]] > priority[text_split[r["text"]]]:
            text_split[r["text"]] = r["split"]
    before = len(rel_rows)
    rel_rows = [r for r in rel_rows if text_split[r["text"]] == r["split"]]
    print(f"relation text-split isolation: {before} -> {len(rel_rows)} rows")

    valid = []
    for r in rel_rows:
        a, b, text = r["person_a"], r["person_b"], r["text"]
        if a == b or a not in text or b not in text:
            continue
        ia, ib = text.find(a), text.find(b)
        if ia < 0 or ib < 0 or not (ia + len(a) <= ib or ib + len(b) <= ia):
            continue
        valid.append(r)
    rel_rows = valid
    for i, r in enumerate(rel_rows, 1):
        r["segment_id"] = f"EXT-{i:05d}"
        r["document_volume"] = r["source"]
    for split in ("train", "dev", "test"):
        subset = [r for r in rel_rows if r["split"] == split]
        write_csv(args.out / split / "relation.csv", subset, fields)
        print(f"relation {split}: {len(subset)} {Counter(r['relation_type'] for r in subset)}")

    # Training-only class-capped variant. Rare classes are kept as-is.
    train = [r for r in rel_rows if r["split"] == "train"]
    rng = random.Random(42)
    caps = {"无关系": 800, "合作": 600, "对立": 600, "家族": 400, "君臣": 250, "朋友": 120, "师生": 120}
    balanced = []
    for lab in LABELS:
        bucket = [r for r in train if r["relation_type"] == lab]
        rng.shuffle(bucket)
        balanced += bucket[:caps[lab]]
    rng.shuffle(balanced)
    write_csv(args.out / "train" / "relationBalanced.csv", balanced, fields)
    print(f"relation balancedTrain: {len(balanced)} {Counter(r['relation_type'] for r in balanced)}")

    print("total NER entities", Counter(e["type"] for r in ner_rows for e in r["entities"]))
    print("total relation", Counter(r["relation_type"] for r in rel_rows))

    source_meta = {
        "C-CLUE": ("https://github.com/jizijing/C-CLUE",
                   "repo has no LICENSE file; OpenKG page: http://openkg.cn/dataset/c-clue",
                   "NER + relation positives"),
        "CHisIEC": ("https://github.com/tangxuemei1995/CHisIEC",
                    "repo has no LICENSE file; cite LREC-COLING 2024 paper",
                    "NER + relation positives + negatives"),
        "SLCoLM": ("https://github.com/tangxuemei1995/SLCoLM",
                   "repo has no LICENSE file; cite IP&M 2026 paper",
                   "NER only"),
        "QSL-Corpus": ("https://github.com/MescoCoder/ChineseAncientNLP",
                       "repo has no LICENSE file; cite the QSL-Corpus paper",
                       "extra negatives + one 师生 example"),
    }
    manifest = []
    for source, (url, license_note, role) in source_meta.items():
        manifest.append({
            "source": source, "url": url, "license": license_note, "role": role,
            "ner_docs": sum(1 for r in ner_rows if r["source"] == source),
            "ner_entities": sum(len(r["entities"]) for r in ner_rows if r["source"] == source),
            "relation_rows": sum(1 for r in rel_rows if r["source"] == source),
            "relation_train": sum(1 for r in rel_rows if r["source"] == source and r["split"] == "train"),
            "relation_dev": sum(1 for r in rel_rows if r["source"] == source and r["split"] == "dev"),
            "relation_test": sum(1 for r in rel_rows if r["source"] == source and r["split"] == "test"),
        })
    write_csv(args.out / "manifest.csv", manifest,
              ["source", "url", "license", "role", "ner_docs", "ner_entities",
               "relation_rows", "relation_train", "relation_dev", "relation_test"])


if __name__ == "__main__":
    main()
