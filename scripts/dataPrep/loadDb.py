#!/usr/bin/env python3
"""把 CSV 数据装载进数据库。

用法：
    python scripts/dataPrep/loadDb.py                      # 默认 DATABASE_URL（MySQL）
    set DATABASE_URL=sqlite:///C:/tmp/historia.db && python scripts/dataPrep/loadDb.py

装载内容（幂等：先清空相关表再插入）：
    dynasty        唐/宋/明三朝
    person         data/dictionaries/person.csv（保留 CBDB 原生 person_id）
    person_alias   data/dictionaries/alias.csv
    person_category + person_category_mapping  data/annotations/personCategory.csv
    person_relation  data/dictionaries/relations.csv
    document       data/corpus/*.txt + manifest.csv + document_registry.csv
    event + event_participant  data/annotations/event.csv + eventParticipant.csv

MySQL 先跑 database/schema.sql 与 seed.sql；SQLite 下由本脚本 create_all 建表。
"""
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app, db  # noqa: E402
from app.models import (  # noqa: E402
    Dynasty, Person, PersonAlias, PersonCategory, PersonCategoryMapping,
    Document, PersonRelation, Event, EventParticipant,
)

DYNASTIES = [
    ("唐", 618, 907), ("宋", 960, 1279), ("明", 1368, 1644),
]
CATEGORIES = ["政治家", "军事家", "文学家", "诗人", "思想家", "史学家",
              "书法家", "宰相", "将领", "其他"]


def read_csv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def intval(s):
    s = (s or "").strip()
    return int(s) if s.lstrip("-").isdigit() else None


def main():
    app = create_app()
    with app.app_context():
        if db.engine.url.get_backend_name() == "sqlite":
            db.create_all()

        # 清表（外键顺序：子表先删）
        for m in (PersonCategoryMapping, EventParticipant, Event, PersonRelation,
                  PersonAlias, PersonCategory, Document, Person, Dynasty):
            db.session.query(m).delete()
        db.session.commit()

        # dynasty
        dyn_id = {}
        for name, start, end in DYNASTIES:
            d = Dynasty(dynasty_name=name, start_year=start, end_year=end)
            db.session.add(d)
            db.session.flush()
            dyn_id[name] = d.dynasty_id

        # person（biography 取本传正文开头 300 字，供画像展示）
        persons = read_csv(ROOT / "data/dictionaries/person.csv")
        corpus_dir0 = ROOT / "data/corpus"
        for r in persons:
            bio = None
            txt = corpus_dir0 / f"{r['person_id']}_{r['name']}.txt"
            if txt.exists():
                bio = txt.read_text(encoding="utf-8").strip()[:300]
            db.session.add(Person(
                person_id=int(r["person_id"]), name=r["name"],
                courtesy_name=r["courtesy_name"] or None,
                pseudonym=r["pseudonym"] or None,
                birth_year=intval(r["birth_year"]), death_year=intval(r["death_year"]),
                dynasty_id=dyn_id.get(r["dynasty"]),
                birthplace=r["birthplace"] or None,
                occupation=r["occupation"] or None,
                biography=bio,
                coverage=r["coverage"] or "full",
            ))
        db.session.flush()
        person_ids = {p.person_id for p in Person.query.with_entities(Person.person_id)}

        # alias
        n = 0
        for r in read_csv(ROOT / "data/dictionaries/alias.csv"):
            if int(r["person_id"]) in person_ids:
                db.session.add(PersonAlias(person_id=int(r["person_id"]),
                                           alias_name=r["alias_name"],
                                           alias_type=r["alias_type"] or None))
                n += 1
        print(f"alias {n}")

        # category + mapping
        cat_id = {}
        for name in CATEGORIES:
            c = PersonCategory(category_name=name)
            db.session.add(c)
            db.session.flush()
            cat_id[name] = c.category_id
        n = 0
        for r in read_csv(ROOT / "data/annotations/personCategory.csv"):
            if int(r["person_id"]) in person_ids and r["category_name"] in cat_id:
                db.session.add(PersonCategoryMapping(
                    person_id=int(r["person_id"]), category_id=cat_id[r["category_name"]],
                    source=r["source"] or None,
                    confidence=float(r["confidence"]) if r["confidence"] else None))
                n += 1
        print(f"category_mapping {n}")

        # relations
        n = skip = 0
        for r in read_csv(ROOT / "data/dictionaries/relations.csv"):
            s, t = int(r["source_id"]), int(r["target_id"])
            if s not in person_ids or t not in person_ids:
                skip += 1
                continue
            db.session.add(PersonRelation(
                source_person_id=s, target_person_id=t,
                relation_type=r["relation_type"],
                start_year=intval(r["start_year"]), end_year=intval(r["end_year"]),
                evidence_text=r["evidence"] or None))
            n += 1
        print(f"relation {n}（跳过表外人物 {skip}）")

        # document：遍历语料 txt，元数据优先取 document_registry，退回 manifest
        registry = {r["person_id"]: r for r in
                    read_csv(ROOT / "data/corpus/document_registry.csv")} \
            if (ROOT / "data/corpus/document_registry.csv").exists() else {}
        manifest = {r["person_id"]: r for r in
                    read_csv(ROOT / "data/corpus/manifest.csv")}
        n = 0
        corpus_dir = ROOT / "data/corpus"
        for txt in sorted(corpus_dir.glob("*.txt")):
            pid = txt.stem.split("_")[0]
            content = txt.read_text(encoding="utf-8")
            reg, man = registry.get(pid), manifest.get(pid, {})
            db.session.add(Document(
                title=(reg or man).get("title") or man.get("volume") or txt.stem,
                author=(reg or {}).get("author") or None,
                dynasty_id=dyn_id.get((reg or man).get("dynasty", "")),
                document_type=(reg or {}).get("document_type") or "正史·列传",
                content=content,
                source_url=(reg or {}).get("source_url") or man.get("source") or None,
            ))
            n += 1
        print(f"document {n}")

        # event + participant（event.csv 无朝代列，按年份归入 dynasty）
        def dyn_of_year(y):
            if y is None:
                return None
            for name, start, end in DYNASTIES:
                if start <= y <= end:
                    return dyn_id[name]
            return None

        ev_id = {}
        n = 0
        for r in read_csv(ROOT / "data/annotations/event.csv"):
            year = intval(r["year"])
            e = Event(event_name=r["event_name"], event_type=r["event_type"],
                      year=year, year_raw=r["year_raw"] or None,
                      location=r["location"] or None, description=r["description"] or None,
                      dynasty_id=dyn_of_year(year),
                      source_citation=r["source_citation"], source_quote=r["source_quote"] or None)
            db.session.add(e)
            db.session.flush()
            ev_id[(r["event_name"], r["year"])] = e.event_id
            n += 1
        print(f"event {n}")
        n = skip = 0
        for r in read_csv(ROOT / "data/annotations/eventParticipant.csv"):
            key = (r["event_name"], r["year"])
            if key not in ev_id or int(r["person_id"]) not in person_ids:
                skip += 1
                continue
            db.session.add(EventParticipant(event_id=ev_id[key],
                                            person_id=int(r["person_id"]),
                                            role=r["role"]))
            n += 1
        print(f"event_participant {n}（跳过 {skip}）")

        db.session.commit()
        print("装载完成:",
              {t: db.session.execute(db.text(f"SELECT COUNT(*) FROM {t}")).scalar()
               for t in ("dynasty", "person", "person_alias", "person_category",
                         "person_category_mapping", "document", "person_relation",
                         "event", "event_participant")})


if __name__ == "__main__":
    main()
