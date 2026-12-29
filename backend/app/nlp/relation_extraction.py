"""对已识别并消歧的人物 mention 两两执行关系分类。"""

from itertools import combinations
import re

from flask import current_app, has_app_context

from app.nlp.model_runtime import get_model_runtime

TRIGGERS = {
    "君臣": ["拜为", "任命", "辅佐", "擢"],
    "家族": ["父", "子", "兄", "弟"],
    "师生": ["从学", "授业", "受业"],
    "合作": ["联合", "结盟", "共同"],
    "对立": ["攻打", "讨伐", "抗击", "击败"],
}


def _sentence_number(text: str, position: int) -> int:
    """Return the sentence ordinal at a character position."""
    return len(re.findall(r"[。！？!?]", text[:max(position, 0)]))


def _local_context(text: str, entity_a: dict, entity_b: dict, limit: int = 440):
    """Crop around a pair and translate global spans to local offsets."""
    first = min(entity_a["start"], entity_b["start"])
    last = max(entity_a["end"], entity_b["end"])
    if last - first > limit - 40:
        return None
    start = max(0, first - 80)
    end = min(len(text), last + 80)
    if end - start > limit:
        excess = end - start - limit
        trim_left = min(excess // 2, first - start)
        start += trim_left
        end = min(len(text), start + limit)
    local_a = {**entity_a, "start": entity_a["start"] - start, "end": entity_a["end"] - start}
    local_b = {**entity_b, "start": entity_b["start"] - start, "end": entity_b["end"] - start}
    return text[start:end], local_a, local_b


def extract_relations(text: str, entities: list[dict]) -> list[dict]:
    """抽取人物关系，每条带原文证据。"""
    if not text or len(entities) < 2:
        return []
    threshold = (
        float(current_app.config.get("RELATION_CONFIDENCE_THRESHOLD", 0.0))
        if has_app_context()
        else 0.0
    )
    runtime = get_model_runtime()
    relations_by_key = {}
    ordered = sorted(entities, key=lambda item: (item.get("start", -1), item.get("end", -1)))

    for entity_a, entity_b in combinations(ordered, 2):
        # Relations in this project are sentence-level. Keep the same sentence and
        # adjacent-sentence context, avoiding quadratic inference over a whole book.
        sentence_a = _sentence_number(text, entity_a.get("start", 0))
        sentence_b = _sentence_number(text, entity_b.get("start", 0))
        if abs(sentence_a - sentence_b) > 1:
            continue
        person_a = entity_a.get("person_id")
        person_b = entity_b.get("person_id")
        if person_a is not None and person_a == person_b:
            continue
        key_a = ("person", person_a) if person_a is not None else (
            "mention", entity_a.get("start"), entity_a.get("end")
        )
        key_b = ("person", person_b) if person_b is not None else (
            "mention", entity_b.get("start"), entity_b.get("end")
        )
        pair_key = tuple(sorted((key_a, key_b), key=repr))

        context = _local_context(text, entity_a, entity_b)
        if context is None:
            continue
        evidence_text, local_a, local_b = context
        prediction = runtime.predict_relation(evidence_text, local_a, local_b)
        if prediction is None or prediction["confidence"] < threshold:
            continue
        relation = {
                "source_person_id": person_a,
                "target_person_id": person_b,
                "person_a": entity_a.get("name"),
                "person_b": entity_b.get("name"),
                "source_span": [entity_a.get("start"), entity_a.get("end")],
                "target_span": [entity_b.get("start"), entity_b.get("end")],
                "evidence_text": evidence_text,
                **prediction,
            }
        merge_key = (pair_key, prediction["relation_type"])
        previous = relations_by_key.get(merge_key)
        if previous is None or relation["confidence"] > previous["confidence"]:
            relations_by_key[merge_key] = relation

    relations = list(relations_by_key.values())
    positive_pairs = {
        key[0] for key, relation in relations_by_key.items()
        if relation["relation_type"] != "无关系"
    }
    return [
        relation for key, relation in relations_by_key.items()
        if relation["relation_type"] != "无关系" or key[0] not in positive_pairs
    ]
