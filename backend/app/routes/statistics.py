"""统计接口：首页数据总览。"""

from flask import Blueprint, jsonify
from sqlalchemy import func

from app import db
from app.models import (Document, Dynasty, Event, Person, PersonAlias,
                        PersonCategory, PersonCategoryMapping, PersonRelation)
from app.services.graph_service import relation_degrees

statistics_bp = Blueprint("statistics", __name__)


@statistics_bp.get("/statistics/overview")
def overview():
    return jsonify({
        "persons": Person.query.count(),
        "documents": Document.query.count(),
        "relations": PersonRelation.query.count(),
        "events": Event.query.count(),
        "aliases": PersonAlias.query.count(),
        "categories": PersonCategoryMapping.query.count(),
    })


@statistics_bp.get("/statistics/dynasty")
def by_dynasty():
    rows = (db.session.query(Dynasty.dynasty_name, func.count(Person.person_id))
            .join(Person, Person.dynasty_id == Dynasty.dynasty_id)
            .group_by(Dynasty.dynasty_name)
            .order_by(Dynasty.start_year).all())
    return jsonify([{"dynasty": name, "count": n} for name, n in rows])


@statistics_bp.get("/statistics/category")
def by_category():
    rows = (db.session.query(PersonCategory.category_name, func.count())
            .join(PersonCategoryMapping,
                  PersonCategoryMapping.category_id == PersonCategory.category_id)
            .group_by(PersonCategory.category_name)
            .order_by(func.count().desc()).all())
    return jsonify([{"category": name, "count": n} for name, n in rows])


@statistics_bp.get("/statistics/relation")
def by_relation():
    types = (db.session.query(PersonRelation.relation_type, func.count())
             .group_by(PersonRelation.relation_type)
             .order_by(func.count().desc()).all())
    deg = relation_degrees()
    top_ids = sorted(deg, key=deg.get, reverse=True)[:20]
    names = {p.person_id: p.name for p in
             Person.query.filter(Person.person_id.in_(top_ids))}
    return jsonify({
        "types": [{"relation_type": t, "count": n} for t, n in types],
        "top_persons": [{"person_id": pid, "name": names.get(pid), "degree": deg[pid]}
                        for pid in top_ids],
    })
