"""人物查询服务。"""

from sqlalchemy import or_

from app.models import (Event, EventParticipant, Person, PersonAlias,
                        PersonCategoryMapping, PersonRelation)


def person_brief(p: Person, categories: dict[int, list[str]] | None = None) -> dict:
    return {
        "person_id": p.person_id,
        "name": p.name,
        "dynasty": p.dynasty.dynasty_name if p.dynasty else None,
        "birth_year": p.birth_year,
        "death_year": p.death_year,
        "birthplace": p.birthplace,
        "categories": (categories or {}).get(p.person_id, []),
    }


def categories_map(person_ids) -> dict[int, list[str]]:
    rows = (PersonCategoryMapping.query
            .filter(PersonCategoryMapping.person_id.in_(person_ids))
            .order_by(PersonCategoryMapping.confidence.desc()))
    out: dict[int, list[str]] = {}
    for r in rows:
        out.setdefault(r.person_id, []).append(r.category.category_name)
    return out


def person_detail(person_id: int) -> dict | None:
    p = Person.query.get(person_id)
    if not p:
        return None
    cats = (PersonCategoryMapping.query
            .filter_by(person_id=person_id)
            .order_by(PersonCategoryMapping.confidence.desc()))
    aliases = PersonAlias.query.filter_by(person_id=person_id).all()
    rels = (PersonRelation.query
            .filter(or_(PersonRelation.source_person_id == person_id,
                        PersonRelation.target_person_id == person_id))
            .all())
    relations = []
    for r in rels:
        other = r.target if r.source_person_id == person_id else r.source
        relations.append({
            "relation_id": r.relation_id,
            "person_id": other.person_id,
            "name": other.name if other else None,
            "relation_type": r.relation_type,
            "direction": "out" if r.source_person_id == person_id else "in",
            "start_year": r.start_year,
            "end_year": r.end_year,
            "evidence": r.evidence_text,
        })
    ev_rows = (EventParticipant.query.filter_by(person_id=person_id)
               .join(Event, Event.event_id == EventParticipant.event_id)
               .order_by(Event.year))
    events = [{"event_id": r.event.event_id, "event_name": r.event.event_name,
               "year": r.event.year, "event_type": r.event.event_type,
               "role": r.role} for r in ev_rows]
    return {
        "person_id": p.person_id,
        "name": p.name,
        "courtesy_name": p.courtesy_name,
        "pseudonym": p.pseudonym,
        "birth_year": p.birth_year,
        "death_year": p.death_year,
        "dynasty": p.dynasty.dynasty_name if p.dynasty else None,
        "birthplace": p.birthplace,
        "occupation": p.occupation,
        "biography": p.biography,
        "coverage": p.coverage,
        "categories": [{"name": c.category.category_name, "source": c.source,
                        "confidence": c.confidence} for c in cats],
        "aliases": [{"alias_name": a.alias_name, "alias_type": a.alias_type}
                    for a in aliases],
        "relations": relations,
        "events": events,
    }
