"""文本抽取与人工审核入库接口。"""

import json
from datetime import datetime

from flask import Blueprint, jsonify, request

from app import db
from app.models import Document, Event, EventParticipant, ExtractionRecord, Person, PersonRelation
from app.nlp.model_runtime import ModelUnavailableError
from app.nlp.preprocessing import mask_corpus_metadata

nlp_bp = Blueprint("nlp", __name__)


def _merge_resolved_entities(entities: list[dict]) -> list[dict]:
    """Merge repeated mentions after resolution while preserving all source spans."""
    merged = {}
    for entity in entities:
        person_id = entity.get("person_id")
        key = ("person", person_id) if person_id is not None else (
            "mention", entity.get("name"), entity.get("start"), entity.get("end")
        )
        mention = {
            "name": entity.get("name"),
            "start": entity.get("start"),
            "end": entity.get("end"),
            "ner_confidence": entity.get("ner_confidence"),
        }
        if key not in merged:
            merged[key] = {
                **entity,
                "name": entity.get("canonical_name") or entity.get("name"),
                "mentions": [mention],
            }
        else:
            merged[key]["mentions"].append(mention)
            merged[key]["ner_confidence"] = max(
                merged[key].get("ner_confidence") or 0,
                entity.get("ner_confidence") or 0,
            )
    return list(merged.values())


@nlp_bp.post("/nlp/extract")
def extract():
    payload = request.get_json(silent=True) or {}
    text = payload.get("text", "")
    tasks = payload.get("tasks", ["ner", "relation", "event"])

    from app.nlp import extract_entities, extract_events, extract_relations, resolve_entities

    # 下游任务依赖人物实体，统一执行 NER → 实体消歧 → RE/Event。
    needs_entities = any(task in tasks for task in ("ner", "relation", "event"))
    try:
        model_text = mask_corpus_metadata(text)
        mentions = extract_entities(model_text) if needs_entities else []
        resolved_mentions = resolve_entities(model_text, mentions) if mentions else []
        relations = extract_relations(model_text, resolved_mentions) if "relation" in tasks else []
        events = extract_events(model_text, resolved_mentions) if "event" in tasks else []
        entities = _merge_resolved_entities(resolved_mentions)
    except ModelUnavailableError as exc:
        return jsonify({"error": "model_unavailable", "message": str(exc)}), 503

    return jsonify({"entities": entities, "relations": relations, "events": events})


def _list_field(payload: dict, name: str) -> list:
    value = payload.get(name, [])
    if not isinstance(value, list):
        raise ValueError(f"{name} 必须是数组")
    return value


@nlp_bp.post("/nlp/review")
def review():
    """保存人工确认结果，并将可落库的关系和事件写入业务表。"""
    payload = request.get_json(silent=True) or {}
    input_text = payload.get("input_text", "")
    document_id = payload.get("document_id")
    if not isinstance(input_text, str) or not input_text.strip():
        return jsonify({"error": "invalid_input", "message": "待审核文本不能为空"}), 400
    if document_id is not None:
        try:
            document_id = int(document_id)
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_document", "message": "document_id 必须是整数"}), 400
        if db.session.get(Document, document_id) is None:
            return jsonify({"error": "invalid_document", "message": "文献不存在"}), 404

    try:
        entities = _list_field(payload, "entities")
        relations = _list_field(payload, "relations")
        events = _list_field(payload, "events")
    except ValueError as exc:
        return jsonify({"error": "invalid_result", "message": str(exc)}), 400

    skipped = []
    saved_relations = 0
    saved_events = 0
    try:
        record = ExtractionRecord(
            document_id=document_id,
            task_type="reviewed_extraction",
            input_text=input_text,
            extracted_result=json.dumps(
                {"entities": entities, "relations": relations, "events": events},
                ensure_ascii=False,
            ),
            review_status="approved",
            created_at=datetime.now(),
        )
        db.session.add(record)
        db.session.flush()

        for index, row in enumerate(relations, start=1):
            relation_type = str(row.get("relation_type", "")).strip()
            source_id = row.get("source_person_id")
            target_id = row.get("target_person_id")
            if relation_type == "无关系":
                skipped.append(f"关系 {index} 为无关系，未写入图谱")
                continue
            try:
                source_id, target_id = int(source_id), int(target_id)
            except (TypeError, ValueError):
                skipped.append(f"关系 {index} 尚未完成实体对齐")
                continue
            if not relation_type:
                skipped.append(f"关系 {index} 缺少关系类型")
                continue
            if source_id == target_id or any(
                db.session.get(Person, person_id) is None for person_id in (source_id, target_id)
            ):
                skipped.append(f"关系 {index} 的人物 ID 无效")
                continue
            evidence = str(row.get("evidence_text") or row.get("evidence") or "").strip()
            duplicate = PersonRelation.query.filter_by(
                source_person_id=source_id,
                target_person_id=target_id,
                relation_type=relation_type,
                document_id=document_id,
            ).filter(PersonRelation.evidence_text == evidence).first()
            if duplicate:
                skipped.append(f"关系 {index} 已存在")
                continue
            db.session.add(PersonRelation(
                source_person_id=source_id,
                target_person_id=target_id,
                relation_type=relation_type,
                confidence=row.get("confidence"),
                evidence_text=evidence,
                document_id=document_id,
            ))
            saved_relations += 1

        source_citation = "文本挖掘工作台"
        if document_id is not None:
            source_citation = db.session.get(Document, document_id).title
        for index, row in enumerate(events, start=1):
            name = str(row.get("event_name", "")).strip()
            event_type = str(row.get("event_type") or "其他").strip()
            if not name:
                skipped.append(f"事件 {index} 缺少事件名称")
                continue
            year = row.get("year")
            try:
                year = int(year) if year not in (None, "") else None
            except (TypeError, ValueError):
                skipped.append(f"事件 {index} 的年份无效")
                continue
            event = Event.query.filter_by(event_name=name, year=year).first()
            if event is None:
                event = Event(
                    event_name=name,
                    event_type=event_type,
                    year=year,
                    year_raw=row.get("year_raw"),
                    location=row.get("location"),
                    description=row.get("description"),
                    dynasty_id=row.get("dynasty_id"),
                    source_citation=str(row.get("source_citation") or source_citation)[:200],
                    source_quote=row.get("source_quote") or row.get("evidence_text"),
                )
                db.session.add(event)
                db.session.flush()
                saved_events += 1
            for participant in row.get("participants", []):
                try:
                    person_id = int(participant.get("person_id"))
                except (AttributeError, TypeError, ValueError):
                    continue
                role = str(participant.get("role") or "参与者")[:20]
                if db.session.get(Person, person_id) is None:
                    continue
                exists = EventParticipant.query.filter_by(
                    event_id=event.event_id, person_id=person_id, role=role
                ).first()
                if not exists:
                    db.session.add(EventParticipant(
                        event_id=event.event_id, person_id=person_id, role=role
                    ))

        db.session.commit()
    except Exception:
        db.session.rollback()
        raise

    return jsonify({
        "record_id": record.record_id,
        "saved": {"relations": saved_relations, "events": saved_events},
        "skipped": skipped,
    }), 201
