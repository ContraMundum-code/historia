"""文本抽取接口。"""

from flask import Blueprint, jsonify, request

from app.nlp.model_runtime import ModelUnavailableError

nlp_bp = Blueprint("nlp", __name__)


@nlp_bp.post("/nlp/extract")
def extract():
    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    tasks = payload.get("tasks", ["ner", "relation", "event"])

    from app.nlp import extract_entities, extract_events, extract_relations, resolve_entities

    # 下游任务依赖人物实体，统一执行 NER → 实体消歧 → RE/Event。
    needs_entities = any(task in tasks for task in ("ner", "relation", "event"))
    try:
        mentions = extract_entities(text) if needs_entities else []
        entities = resolve_entities(text, mentions) if mentions else []
        relations = extract_relations(text, entities) if "relation" in tasks else []
        events = extract_events(text, entities) if "event" in tasks else []
    except ModelUnavailableError as exc:
        return jsonify({"error": "model_unavailable", "message": str(exc)}), 503

    return jsonify({"entities": entities, "relations": relations, "events": events})
