#!/usr/bin/env python3
"""Mine friend/teacher examples from the project corpus without split leakage.

CBDB's relation table supplies the person pair and label; the biography corpus
supplies a sentence/window where both names actually occur.  Every output row is
therefore traceable to a CBDB pair and a source snippet.

The supplement is intentionally capped.  Labels come from CBDB, while the
surrounding text must contain both names and a relation-specific cue.  Held-out
texts and held-out person pairs are excluded before a candidate can enter train.
``source=historia-corpus-supplement`` keeps the rows easy to review, but the
training code treats them exactly like other training samples.
"""

import argparse
import csv
import json
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

from opencc import OpenCC

FIELDS = ["segment_id", "text", "person_a", "person_b", "relation_type", "evidence",
          "document_volume", "source", "source_id", "quality", "split"]
LABELS = ["无关系", "合作", "对立", "师生", "家族", "朋友", "君臣"]

DEBRIS = re.compile(r"[│┬├└─]|学案表|【出处】|（见|\(见")
CUE_FRIEND = re.compile(
    r"善(?!类|人|政|行|化)|友|交游|交往|游|厚|契|亲|密|好|往还|唱和|往来|"
    r"同游|共学|同学|相得|莫逆|定交|为友|结"
)
CUE_TEACHER = re.compile(
    r"师事|受业|(?<!讲)学于|从学|门人|弟子|授业|受学|师从|卒业|传其学|事之|学焉|请益"
)
BAD_FRIEND = re.compile(r"座主|师事|受业|门生|门人|弟子|师从|复师|师于")
BAD_TEACHER = re.compile(r"学案|序录|师友|讲学于|门下|从游|[○〈〉]")
RELATION_RULES = {"朋友": (CUE_FRIEND, BAD_FRIEND), "师生": (CUE_TEACHER, BAD_TEACHER)}
DEFAULT_LIMITS = {"朋友": 220, "师生": 160}
FALLBACK_FLOORS = {"朋友": 150, "师生": 100}
SUPPLEMENT_SOURCES = {"historia-corpus", "historia-corpus-supplement", "CHisIEC-ruler-supplement"}


def load_persons(root: Path) -> dict[str, str]:
    rows = csv.DictReader((root / "data/dictionaries/person.csv").open(encoding="utf-8-sig"))
    return {r["person_id"]: r["name"] for r in rows}


def load_person_mentions(root: Path) -> dict[str, list[str]]:
    name_ids = load_name_ids(root)
    mentions = defaultdict(set)
    for row in csv.DictReader((root / "data/dictionaries/person.csv").open(encoding="utf-8-sig")):
        mentions[row["person_id"]].add(row["name"])
    for row in csv.DictReader((root / "data/dictionaries/alias.csv").open(encoding="utf-8-sig")):
        if len(row["alias_name"]) >= 2 and len(name_ids[row["alias_name"]]) == 1:
            mentions[row["person_id"]].add(row["alias_name"])
    return {pid: sorted(names, key=lambda name: (-len(name), name)) for pid, names in mentions.items()}


def load_births(root: Path) -> dict[str, str]:
    rows = csv.DictReader((root / "data/dictionaries/person.csv").open(encoding="utf-8-sig"))
    return {r["person_id"]: r["birth_year"] for r in rows}


def load_name_ids(root: Path) -> dict[str, set[str]]:
    names = defaultdict(set)
    for row in csv.DictReader((root / "data/dictionaries/person.csv").open(encoding="utf-8-sig")):
        names[row["name"]].add(row["person_id"])
    for row in csv.DictReader((root / "data/dictionaries/alias.csv").open(encoding="utf-8-sig")):
        names[row["alias_name"]].add(row["person_id"])
    return names


def load_relations(root: Path) -> list[dict]:
    return list(csv.DictReader((root / "data/dictionaries/relations.csv").open(encoding="utf-8-sig")))


def load_texts(root: Path) -> dict[str, str]:
    return {p.name.split("_", 1)[0]: p.read_text(encoding="utf-8")
            for p in (root / "data/corpus").glob("*.txt")}


def load_text_set(path: Path) -> list[str]:
    return [r["text"] for r in csv.DictReader(path.open(encoding="utf-8-sig"))]


def clean(text: str) -> str:
    text = re.sub(r"【出处】[^\n]*", "", text)
    return re.sub(r"\s+", " ", text).strip()


def overlaps(text: str, others: list[str]) -> bool:
    return any(text in other or other in text for other in others)


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[。！？])", text) if s.strip()]


def candidates(person_mentions, relations, texts, blocked, blocked_pairs, blocked_pair_ids,
               rel_type, cue, bad, require_cue):
    out, seen = [], set()
    for rel in relations:
        if rel["relation_type"] != rel_type:
            continue
        names_a = person_mentions.get(rel["source_id"], [])
        names_b = person_mentions.get(rel["target_id"], [])
        if not names_a or not names_b:
            continue
        if frozenset((rel["source_id"], rel["target_id"])) in blocked_pair_ids:
            continue
        for pid in {rel["source_id"], rel["target_id"]}:
            ss = sentences(texts.get(pid, ""))
            for i in range(len(ss)):
                for span in (1, 2, 3):
                    if i + span > len(ss):
                        continue
                    text = clean("".join(ss[i:i + span]))
                    if len(text) < 20 or len(text) > 280 or text.count("、") > 8:
                        continue
                    found_a = [name for name in names_a if name in text]
                    found_b = [name for name in names_b if name in text]
                    if not found_a or not found_b or DEBRIS.search(text) or bad.search(text):
                        continue
                    if overlaps(text, blocked):
                        continue
                    match = cue.search(text)
                    if require_cue and not match:
                        continue
                    best = None
                    if match:
                        for a in found_a:
                            for b in found_b:
                                if a == b or frozenset((a, b)) in blocked_pairs:
                                    continue
                                for m in cue.finditer(text):
                                    distance = max(abs(text.find(a) - m.start()), abs(text.find(b) - m.start()))
                                    score = distance * 10 + abs(text.find(a) - text.find(b))
                                    if best is None or score < best[0]:
                                        best = (score, distance, a, b)
                        if best is None or best[1] > 60:
                            continue
                        _, _, a, b = best
                    else:
                        pairs = [(a, b) for a in found_a for b in found_b
                                 if a != b and frozenset((a, b)) not in blocked_pairs]
                        if not pairs:
                            continue
                        a, b = min(pairs, key=lambda pair: abs(text.find(pair[0]) - text.find(pair[1])))
                    key = (text, frozenset((rel["source_id"], rel["target_id"])))
                    if key in seen:
                        continue
                    seen.add(key)
                    score = span * 100
                    if match:
                        score += min(abs(text.find(a) - m.start()) + abs(text.find(b) - m.start())
                                     for m in cue.finditer(text))
                    else:
                        score += 999
                    out.append({"score": score, "src": rel["source_id"], "tgt": rel["target_id"],
                                "a": a, "b": b, "text": text, "cue": bool(match)})
    out.sort(key=lambda c: (c["score"], len(c["text"])))
    return out


def take_round(cand, limit, max_per_pair):
    by = defaultdict(list)
    for c in cand:
        by[(c["src"], c["tgt"])].append(c)
    out = []
    for rank in range(max_per_pair):
        for key in sorted(by):
            if len(out) >= limit:
                break
            if len(by[key]) > rank:
                out.append(by[key][rank])
        if len(out) >= limit:
            break
    return out


def unique_rows(cand, limit, max_per_pair):
    out = take_round(cand, limit * 2, max_per_pair)
    seen, rows = set(), []
    for c in out:
        key = (c["text"], frozenset((c["a"], c["b"])))
        if key in seen:
            continue
        seen.add(key)
        rows.append(c)
        if len(rows) >= limit:
            break
    return rows


def build(root: Path, limits: dict[str, int], blocked: list[str], blocked_pairs: set[frozenset[str]],
          blocked_pair_ids: set[frozenset[str]]):
    person_mentions = load_person_mentions(root)
    births = load_births(root)
    relations = load_relations(root)
    texts = load_texts(root)

    selected, used_keys = {}, set()
    for rel_type, (cue, bad) in RELATION_RULES.items():
        group = unique_rows(
            candidates(person_mentions, relations, texts, blocked, blocked_pairs, blocked_pair_ids,
                       rel_type, cue, bad, True),
            limits[rel_type], 10,
        )
        group = [c for c in group if (c["text"], frozenset((c["a"], c["b"]))) not in used_keys]
        fallback_target = min(limits[rel_type], FALLBACK_FLOORS[rel_type])
        if len(group) < fallback_target:
            fallback = candidates(person_mentions, relations, texts, blocked, blocked_pairs, blocked_pair_ids,
                                  rel_type, cue, bad, False)
            group_keys = used_keys | {(c["text"], frozenset((c["a"], c["b"]))) for c in group}
            fallback = [c for c in fallback if (c["text"], frozenset((c["a"], c["b"]))) not in group_keys]
            group += unique_rows(fallback, fallback_target - len(group), 2)
        selected[rel_type] = group[:limits[rel_type]]
        used_keys.update((c["text"], frozenset((c["a"], c["b"]))) for c in selected[rel_type])

    rows = []
    for rel_type, group in selected.items():
        for i, c in enumerate(group, 1):
            a, b = c["a"], c["b"]
            if rel_type == "朋友":
                if c["text"].find(a) > c["text"].find(b):
                    a, b = b, a
            else:
                # CBDB's 师生 direction is inconsistent.  The teacher is normally
                # the older person; fall back to the CBDB source when dates tie.
                ya, yb = births.get(c["src"], ""), births.get(c["tgt"], "")
                teacher_is_src = True
                if ya and yb and ya.isdigit() and yb.isdigit():
                    teacher_is_src = int(ya) <= int(yb)
                if not teacher_is_src:
                    a, b = b, a
            rows.append({
                "segment_id": "", "text": c["text"], "person_a": a, "person_b": b,
                "relation_type": rel_type, "evidence": f"CBDB {rel_type}",
                "document_volume": "historia-corpus", "source": "historia-corpus-supplement",
                "source_id": f"CBDB:{rel_type}:{c['src']}-{c['tgt']}:{i}",
                "quality": "high", "split": "train",
            })
    return rows


def is_explicit_ruler(name: str) -> bool:
    """Accept only unambiguous imperial mentions omitted by the base mapper."""
    return (
        name in {"帝", "武后", "则天", "后主"}
        or (2 <= len(name) <= 6 and name.endswith(("帝", "宗", "祖", "皇")))
    )


def build_chisie_ruler_supplement(chisie_root: Path, blocked: list[str],
                                   blocked_pairs: set[frozenset[str]]) -> list[dict]:
    """Recover high-confidence ruler/subordinate rows from CHisIEC's train split."""
    converter = OpenCC("t2s")
    path = chisie_root / "data/re/coling_train.json"
    data = json.load(path.open(encoding="utf-8"))
    rows, seen = [], set()
    for index, item in enumerate(data, 1):
        text, entities = item["tokens"], item["entities"]
        pair_types = defaultdict(set)
        directed = []
        for relation in item.get("relations", []):
            head, tail = relation["head"], relation["tail"]
            if not (0 <= head < len(entities) and 0 <= tail < len(entities)) or head == tail:
                continue
            key = tuple(sorted((head, tail)))
            pair_types[key].add(relation["type"])
            if relation["type"] == "上下级":
                directed.append((head, tail, key))
        converted_text = converter.convert(text)
        for head, tail, key in directed:
            # Conflicting annotations for the same pair are not suitable as a
            # single-label training example.
            if pair_types[key] != {"上下级"}:
                continue
            superior = converter.convert(entities[head]["span"])
            subordinate = converter.convert(entities[tail]["span"])
            if not is_explicit_ruler(superior) or len(subordinate) < 2:
                continue
            if superior not in converted_text or subordinate not in converted_text:
                continue
            if frozenset((superior, subordinate)) in blocked_pairs:
                continue
            if overlaps(converted_text, blocked):
                continue
            grain = (converted_text, superior, subordinate)
            if grain in seen:
                continue
            seen.add(grain)
            rows.append({
                "segment_id": "", "text": converted_text,
                "person_a": superior, "person_b": subordinate,
                "relation_type": "君臣", "evidence": "predicate=上下级; explicit ruler title",
                "document_volume": "CHisIEC", "source": "CHisIEC-ruler-supplement",
                "source_id": f"train:{index}:{head}-{tail}",
                "quality": "high", "split": "train",
            })
    return rows


def write_supplement(path: Path, rows: list[dict]):
    for i, row in enumerate(rows, 1):
        row["segment_id"] = f"EXT-FT{i:04d}"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def apply_supplement(root: Path, rows: list[dict]):
    train_path = root / "modelTraining/data/train/relation.csv"
    balanced_path = root / "modelTraining/data/train/relationBalanced.csv"
    manifest_path = root / "modelTraining/data/manifest.csv"

    sources_to_replace = {"historia-corpus", "historia-corpus-supplement"}
    sources_to_replace.update(r["source"] for r in rows)
    train = [r for r in csv.DictReader(train_path.open(encoding="utf-8-sig"))
             if r["source"] not in sources_to_replace]
    existing = {(r["text"], frozenset((r["person_a"], r["person_b"]))) for r in train}
    added = [r for r in rows if (r["text"], frozenset((r["person_a"], r["person_b"]))) not in existing]
    train += added
    with train_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(train)

    caps = {"无关系": 800, "合作": 850, "对立": 550, "家族": 500,
            "君臣": 350, "朋友": 300, "师生": 250}
    rng = random.Random(42)
    balanced = []
    for label in LABELS:
        bucket = [r for r in train if r["relation_type"] == label]
        rng.shuffle(bucket)
        balanced.extend(bucket[:caps[label]])
    rng.shuffle(balanced)
    with balanced_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(balanced)

    manifest = list(csv.DictReader(manifest_path.open(encoding="utf-8-sig")))
    manifest = [r for r in manifest if r["source"] not in sources_to_replace]
    source_meta = {
        "historia-corpus-supplement": (
            "data/corpus + data/dictionaries/relations.csv", "project-internal",
            "friend/teacher train supplement",
        ),
        "CHisIEC-ruler-supplement": (
            "https://github.com/tangxuemei1995/CHisIEC", "repo has no LICENSE file; cite LREC-COLING 2024 paper",
            "recovered explicit-ruler train rows",
        ),
    }
    for source, count in Counter(r["source"] for r in added).items():
        url, license_name, role = source_meta[source]
        manifest.append({
            "source": source, "url": url, "license": license_name, "role": role,
            "ner_docs": "0", "ner_entities": "0", "relation_rows": str(count),
            "relation_train": str(count), "relation_dev": "0", "relation_test": "0",
        })
    with manifest_path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(manifest[0].keys()))
        w.writeheader()
        w.writerows(manifest)

    print(f"applied {len(added)} rows; train {len(train)}; balanced {len(balanced)}")
    print(Counter(r["relation_type"] for r in added))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2])
    ap.add_argument("--chisie", type=Path, default=None,
                    help="optional CHisIEC checkout used to recover explicit-ruler train rows")
    ap.add_argument("--out", type=Path, default=None)
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()

    blocked = load_text_set(args.root / "data/annotations/testSet.csv")
    for name in ("dev", "test"):
        blocked += load_text_set(args.root / f"modelTraining/data/{name}/relation.csv")
    blocked_pairs = set()
    blocked_pair_ids = set()
    name_ids = load_name_ids(args.root)
    for name in ("dev", "test"):
        rows = csv.DictReader((args.root / f"modelTraining/data/{name}/relation.csv").open(encoding="utf-8-sig"))
        for row in rows:
            blocked_pairs.add(frozenset((row["person_a"], row["person_b"])))
            ids_a, ids_b = name_ids.get(row["person_a"], set()), name_ids.get(row["person_b"], set())
            if len(ids_a) == len(ids_b) == 1:
                blocked_pair_ids.add(frozenset((next(iter(ids_a)), next(iter(ids_b)))))

    rows = build(args.root, DEFAULT_LIMITS, blocked, blocked_pairs, blocked_pair_ids)
    if args.chisie:
        rows += build_chisie_ruler_supplement(args.chisie, blocked, blocked_pairs)
    print("supplement", len(rows), Counter(r["relation_type"] for r in rows))
    if args.out:
        write_supplement(args.out, rows)
        print("wrote", args.out)
    if args.apply:
        apply_supplement(args.root, rows)
    elif not args.out:
        raise SystemExit("use --apply to merge, or --out to write a preview file")


if __name__ == "__main__":
    main()
