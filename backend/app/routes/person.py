"""人物相关接口。"""

from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_

from app import db
from app.models import (Dynasty, Person, PersonAlias, PersonCategory,
                        PersonCategoryMapping)
from app.services.person_service import (categories_map, person_brief,
                                         person_detail)

person_bp = Blueprint("person", __name__)


def _page_args():
    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    return page, per_page


@person_bp.get("/persons")
def list_persons():
    """人物列表。筛选：name/dynasty_id/category/birth_from/birth_to/coverage；分页。"""
    q = Person.query
    name = request.args.get("name", "").strip()
    if name:
        alias_match = (PersonAlias.query.with_entities(PersonAlias.person_id)
                       .filter(PersonAlias.alias_name.contains(name)))
        q = q.filter(or_(Person.name.contains(name),
                         Person.courtesy_name.contains(name),
                         Person.pseudonym.contains(name),
                         Person.person_id.in_(alias_match)))
    dynasty_id = request.args.get("dynasty_id", type=int)
    if dynasty_id:
        q = q.filter(Person.dynasty_id == dynasty_id)
    category = request.args.get("category", "").strip()
    if category:
        sub = (PersonCategoryMapping.query
               .with_entities(PersonCategoryMapping.person_id)
               .join(PersonCategory,
                     PersonCategory.category_id == PersonCategoryMapping.category_id)
               .filter(PersonCategory.category_name == category))
        q = q.filter(Person.person_id.in_(sub))
    birth_from = request.args.get("birth_from", type=int)
    if birth_from is not None:
        q = q.filter(Person.birth_year >= birth_from)
    birth_to = request.args.get("birth_to", type=int)
    if birth_to is not None:
        q = q.filter(Person.birth_year <= birth_to)
    coverage = request.args.get("coverage", "full")
    if coverage in ("full", "stub"):
        q = q.filter(Person.coverage == coverage)

    page, per_page = _page_args()
    total = q.count()
    items = (q.order_by(Person.person_id)
             .offset((page - 1) * per_page).limit(per_page).all())
    cats = categories_map([p.person_id for p in items])
    return jsonify({"items": [person_brief(p, cats) for p in items],
                    "total": total, "page": page, "per_page": per_page})


@person_bp.get("/persons/<int:person_id>")
def get_person(person_id: int):
    detail = person_detail(person_id)
    if detail is None:
        return jsonify({"error": "person not found"}), 404
    return jsonify(detail)


@person_bp.post("/persons")
def create_person():
    """人工确认后创建边界人物；不会由 NER 自动调用。"""
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("name") or "").strip()
    if not name or len(name) > 100:
        return jsonify({"error": "invalid_person", "message": "人物姓名不能为空且不超过 100 字"}), 400
    dynasty_id = payload.get("dynasty_id")
    if dynasty_id not in (None, ""):
        try:
            dynasty_id = int(dynasty_id)
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_dynasty", "message": "朝代 ID 无效"}), 400
        if db.session.get(Dynasty, dynasty_id) is None:
            return jsonify({"error": "invalid_dynasty", "message": "所选朝代不存在"}), 400
    else:
        dynasty_id = None
    existing = Person.query.filter_by(name=name, dynasty_id=dynasty_id).first()
    if existing:
        return jsonify({"error": "duplicate_person", "message": "同朝代的同名人物已经存在", "person_id": existing.person_id}), 409
    person = Person(
        name=name,
        dynasty_id=dynasty_id,
        occupation=str(payload.get("occupation") or "").strip()[:100] or None,
        source_note=str(payload.get("source_note") or "用户审核创建").strip(),
        coverage="stub",
    )
    db.session.add(person)
    db.session.flush()
    aliases = payload.get("aliases", [])
    if isinstance(aliases, list):
        for alias in {str(value).strip() for value in aliases if str(value).strip()}:
            if alias != name and len(alias) <= 100:
                db.session.add(PersonAlias(person_id=person.person_id, alias_name=alias, alias_type="用户确认"))
    db.session.commit()
    return jsonify({
        "person_id": person.person_id,
        "name": person.name,
        "dynasty_id": person.dynasty_id,
        "dynasty": person.dynasty.dynasty_name if person.dynasty else None,
        "coverage": person.coverage,
    }), 201


@person_bp.get("/persons/<int:person_id>/relations")
def person_relations(person_id: int):
    detail = person_detail(person_id)
    if detail is None:
        return jsonify({"error": "person not found"}), 404
    return jsonify({"person_id": person_id, "name": detail["name"],
                    "relations": detail["relations"]})


@person_bp.get("/dynasties")
def dynasties():
    rows = Dynasty.query.order_by(Dynasty.start_year).all()
    counts = dict(Person.query.with_entities(Person.dynasty_id, func.count())
                  .group_by(Person.dynasty_id).all())
    return jsonify([{"dynasty_id": d.dynasty_id, "dynasty_name": d.dynasty_name,
                     "start_year": d.start_year, "end_year": d.end_year,
                     "person_count": counts.get(d.dynasty_id, 0)} for d in rows])


@person_bp.post("/dynasties")
def create_dynasty():
    payload = request.get_json(silent=True) or {}
    name = str(payload.get("dynasty_name") or "").strip()
    if not name or len(name) > 50:
        return jsonify({"error": "invalid_dynasty", "message": "朝代名称不能为空且不超过 50 字"}), 400
    existing = Dynasty.query.filter(Dynasty.dynasty_name == name).first()
    if existing:
        return jsonify({"error": "duplicate_dynasty", "message": "该朝代已经存在"}), 409
    try:
        start_year = int(payload["start_year"]) if payload.get("start_year") not in (None, "") else None
        end_year = int(payload["end_year"]) if payload.get("end_year") not in (None, "") else None
    except (TypeError, ValueError):
        return jsonify({"error": "invalid_dynasty", "message": "起止年份必须是整数"}), 400
    if start_year is not None and end_year is not None and start_year > end_year:
        return jsonify({"error": "invalid_dynasty", "message": "起始年份不能晚于结束年份"}), 400
    dynasty = Dynasty(dynasty_name=name, start_year=start_year, end_year=end_year)
    db.session.add(dynasty)
    db.session.commit()
    return jsonify({
        "dynasty_id": dynasty.dynasty_id,
        "dynasty_name": dynasty.dynasty_name,
        "start_year": dynasty.start_year,
        "end_year": dynasty.end_year,
        "person_count": 0,
    }), 201
