"""对已识别并消歧的人物 mention 两两执行关系分类。"""

from itertools import combinations

from flask import current_app, has_app_context

from app.nlp.model_runtime import get_model_runtime

TRIGGERS = {
    "君臣": ["拜为", "任命", "辅佐", "擢"],
    "家族": ["父", "子", "兄", "弟"],
    "师生": ["从学", "授业", "受业"],
    "合作": ["联合", "结盟", "共同"],
    "对立": ["攻打", "讨伐", "抗击", "击败"],
}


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
    relations = []
    seen_pairs = set()
    ordered = sorted(entities, key=lambda item: (item.get("start", -1), item.get("end", -1)))

    for entity_a, entity_b in combinations(ordered, 2):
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
        pair_key = (key_a, key_b)
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)

        prediction = runtime.predict_relation(text, entity_a, entity_b)
        if prediction is None or prediction["confidence"] < threshold:
            continue
        relations.append(
            {
                "source_person_id": person_a,
                "target_person_id": person_b,
                "person_a": entity_a.get("name"),
                "person_b": entity_b.get("name"),
                "source_span": [entity_a.get("start"), entity_a.get("end")],
                "target_span": [entity_b.get("start"), entity_b.get("end")],
                "evidence_text": text,
                **prediction,
            }
        )
    return relations
