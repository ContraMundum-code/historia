"""人物相关接口。"""

from flask import Blueprint, jsonify, request
from sqlalchemy import func, or_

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
