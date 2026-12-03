"""历史事件接口。"""

from flask import Blueprint, jsonify, request

from app.models import Event, EventParticipant

event_bp = Blueprint("event", __name__)


def _brief(e: Event) -> dict:
    return {"event_id": e.event_id, "event_name": e.event_name,
            "event_type": e.event_type, "year": e.year, "year_raw": e.year_raw,
            "location": e.location, "source_citation": e.source_citation}


@event_bp.get("/events")
def list_events():
    """事件列表。筛选：event_type/dynasty_id/year_from/year_to/q；按年份排序分页。"""
    q = Event.query
    event_type = request.args.get("event_type", "").strip()
    if event_type:
        q = q.filter(Event.event_type == event_type)
    dynasty_id = request.args.get("dynasty_id", type=int)
    if dynasty_id:
        q = q.filter(Event.dynasty_id == dynasty_id)
    year_from = request.args.get("year_from", type=int)
    if year_from is not None:
        q = q.filter(Event.year >= year_from)
    year_to = request.args.get("year_to", type=int)
    if year_to is not None:
        q = q.filter(Event.year <= year_to)
    kw = request.args.get("q", "").strip()
    if kw:
        q = q.filter(Event.event_name.contains(kw))

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    total = q.count()
    items = (q.order_by(Event.year, Event.event_id)
             .offset((page - 1) * per_page).limit(per_page).all())
    return jsonify({"items": [_brief(e) for e in items],
                    "total": total, "page": page, "per_page": per_page})


@event_bp.get("/events/<int:event_id>")
def get_event(event_id: int):
    e = Event.query.get(event_id)
    if not e:
        return jsonify({"error": "event not found"}), 404
    parts = (EventParticipant.query.filter_by(event_id=event_id)
             .join(EventParticipant.person).all())
    out = _brief(e)
    out.update({
        "description": e.description,
        "source_quote": e.source_quote,
        "participants": [{"person_id": r.person_id,
                          "name": r.person.name if r.person else None,
                          "role": r.role} for r in parts],
    })
    return jsonify(out)
