"""图谱智能问答服务：AI 能力的下游应用。

把用户自然语言问题转成对结构化知识图谱的查询，再把检索到的证据组织成答案：

    问题 → 意图解析（大模型，回退到关键词规则）
         → 人物对齐（姓名/字/号/别名匹配到 person_id）
         → 图谱取证（关系、人物档案、参与事件）
         → 答案生成（大模型基于证据组织语言，回退到模板拼接）

大模型只负责“理解与表达”，一切事实都来自数据库并可回溯到原文证据；
未配置大模型时整条链路退化为纯规则版本，功能仍然可用。
"""

import json
import re

from sqlalchemy import or_

from app import db
from app.models import (Document, Event, EventParticipant, Person, PersonAlias,
                        PersonRelation)
from app.services import llm_client

INTENTS = ("relation", "person", "events")

_RELATION_KEYWORDS = ("关系", "交往", "认识", "好友", "朋友", "什么关系", "联系")
_EVENT_KEYWORDS = ("事件", "经历", "参与", "事迹")
_PERSON_KEYWORDS = ("是谁", "介绍", "生平", "资料", "简介", "哪", "什么")


def _all_name_spans() -> list[tuple[str, int]]:
    """所有人名与别名的 (称谓, person_id) 列表，长称谓优先匹配。"""
    spans = []
    for p in Person.query.all():
        spans.append((p.name, p.person_id))
    for a in PersonAlias.query.all():
        spans.append((a.alias_name, a.person_id))
    return sorted(set(spans), key=lambda x: len(x[0]), reverse=True)


def match_persons(question: str) -> list[dict]:
    """把问题中的人物称谓对齐到 person_id，最长匹配优先、避免重叠。"""
    matched, covered = [], set()
    for name, pid in _all_name_spans():
        if not name or len(name) < 2:
            continue
        for m in re.finditer(re.escape(name), question):
            span = set(range(m.start(), m.end()))
            if span & covered:
                continue
            covered |= span
            matched.append({"person_id": pid, "name": name, "matched": name})
    # 同一人物可能命中姓名和别名，按 person_id 去重
    seen, out = set(), []
    for item in matched:
        if item["person_id"] not in seen:
            seen.add(item["person_id"])
            out.append(item)
    return out


def _detect_intent_local(question: str, person_count: int) -> str:
    """无大模型时的意图分类规则。"""
    if any(k in question for k in _RELATION_KEYWORDS):
        return "relation"
    if any(k in question for k in _EVENT_KEYWORDS):
        return "events"
    if any(k in question for k in _PERSON_KEYWORDS):
        return "person"
    return "relation" if person_count >= 2 else "person"


_INTENT_PROMPT = """你是历史知识图谱问答系统的意图解析器。用户问题如下：

{question}

请输出严格 JSON，不要输出其他内容：
{{"intent": <"relation"|"person"|"events">, "person_names": [<问题中提到的人物姓名或称谓>]}}
intent 含义：relation=询问人物之间关系；person=查询人物资料；events=查询人物参与事件。"""


def _detect_intent_llm(question: str) -> tuple[str | None, list[str]]:
    """用大模型解析意图与人物提及；失败返回 (None, [])。"""
    if not llm_client.configured():
        return None, []
    text = llm_client.chat(
        [{"role": "user", "content": _INTENT_PROMPT.format(question=question)}],
        json_object=True)
    if not text:
        return None, []
    try:
        data = json.loads(re.sub(r"^```(json)?|```$", "", text.strip(), flags=re.M))
        intent = data.get("intent") if data.get("intent") in INTENTS else None
        names = [str(n) for n in data.get("person_names", []) if n]
        return intent, names
    except (ValueError, AttributeError):
        return None, []


def _detect_intent(question: str, persons: list[dict]) -> str:
    intent, _ = _detect_intent_llm(question)
    if intent:
        return intent
    return _detect_intent_local(question, len(persons))


def _doc_title(document_id) -> str | None:
    if document_id is None:
        return None
    doc = db.session.get(Document, document_id)
    return doc.title if doc else None


def _relation_facts(person_ids: list[int]) -> list[dict]:
    """检索这些人物两两之间的全部关系边作为证据。"""
    facts = []
    for rel in (PersonRelation.query
                .filter(or_(PersonRelation.source_person_id.in_(person_ids),
                            PersonRelation.target_person_id.in_(person_ids)))
                .all()):
        a, b = rel.source_person_id, rel.target_person_id
        if a not in person_ids or b not in person_ids:
            continue
        facts.append({
            "source_person_id": a,
            "source_name": rel.source.name if rel.source else None,
            "target_person_id": b,
            "target_name": rel.target.name if rel.target else None,
            "relation_type": rel.relation_type,
            "confidence": rel.confidence,
            "evidence_text": rel.evidence_text,
            "document_title": _doc_title(rel.document_id),
        })
    return facts


def _person_profiles(person_ids: list[int]) -> list[dict]:
    profiles = []
    for pid in person_ids:
        p = db.session.get(Person, pid)
        if not p:
            continue
        aliases = [a.alias_name for a in PersonAlias.query.filter_by(person_id=pid)]
        profiles.append({
            "person_id": pid,
            "name": p.name,
            "courtesy_name": p.courtesy_name,
            "pseudonym": p.pseudonym,
            "dynasty": p.dynasty.dynasty_name if p.dynasty else None,
            "birth_year": p.birth_year,
            "death_year": p.death_year,
            "birthplace": p.birthplace,
            "occupation": p.occupation,
            "aliases": aliases,
            "biography": (p.biography or "")[:200],
        })
    return profiles


def _event_facts(person_ids: list[int]) -> list[dict]:
    rows = (EventParticipant.query
            .filter(EventParticipant.person_id.in_(person_ids))
            .join(Event, Event.event_id == EventParticipant.event_id)
            .order_by(Event.year)
            .all())
    return [{
        "person_id": r.person_id,
        "event_name": r.event.event_name,
        "year": r.event.year,
        "event_type": r.event.event_type,
        "role": r.role,
        "location": r.event.location,
        "source_citation": r.event.source_citation,
    } for r in rows]


def _retrieve(persons: list[dict], intent: str) -> dict:
    person_ids = [p["person_id"] for p in persons]
    if intent == "relation":
        return {"relations": _relation_facts(person_ids)}
    if intent == "events":
        return {"events": _event_facts(person_ids)}
    return {"persons": _person_profiles(person_ids)}


def _compose_local(question: str, persons: list[dict],
                   evidence: dict) -> str:
    """无大模型时的模板答案。"""
    names = "、".join(p["name"] for p in persons) if persons else "问题中提到的人物"
    if "relations" in evidence:
        facts = evidence["relations"]
        if not facts:
            return (f"知识图谱中暂未收录{names}之间的直接关系记录，"
                    "可以通过文本挖掘工作台从古籍中抽取补充。")
        lines = [f"根据知识图谱中可回溯的原文证据，{names}之间的关系如下："]
        for f in facts:
            conf = f"{f['confidence']:.2f}" if f["confidence"] is not None else "未知"
            src = f"（出处：{f['document_title']}）" if f["document_title"] else ""
            lines.append(
                f"- {f['source_name']} → {f['target_name']}：{f['relation_type']}"
                f"，置信度 {conf}{src}。证据：{f['evidence_text']}")
        return "\n".join(lines)
    if "events" in evidence:
        events = evidence["events"]
        if not events:
            return f"知识图谱中暂未收录{names}参与的历史事件。"
        lines = [f"{names}参与的历史事件："]
        for e in events:
            year = e["year"] if e["year"] is not None else "年份不详"
            lines.append(f"- {year} {e['event_name']}（角色：{e['role']}，出处：{e['source_citation']}）")
        return "\n".join(lines)
    profiles = evidence.get("persons", [])
    if not profiles:
        return "知识图谱中未找到相关人物，请尝试输入人物姓名、字或号。"
    lines = []
    for p in profiles:
        years = "生卒年不详"
        if p["birth_year"] or p["death_year"]:
            years = f"{p['birth_year'] or '?'}—{p['death_year'] or '?'}"
        alias = f"，别名：{'、'.join(p['aliases'])}" if p["aliases"] else ""
        occ = f"，身份：{p['occupation']}" if p["occupation"] else ""
        lines.append(f"- {p['name']}（{p['dynasty'] or '朝代不详'}，{years}{alias}{occ}）")
    return "\n".join(lines)


_ANSWER_PROMPT = """你是历史知识图谱问答助手。请只根据下面的结构化证据回答用户问题，
不要编造证据之外的内容；答案中保留关键证据的原文引文，并在句末标注出处文献。

用户问题：{question}

结构化证据（JSON）：
{evidence}

请用简洁的中文回答。"""


def _compose_llm(question: str, evidence: dict) -> str | None:
    if not llm_client.configured():
        return None
    return llm_client.chat([{
        "role": "user",
        "content": _ANSWER_PROMPT.format(
            question=question, evidence=json.dumps(evidence, ensure_ascii=False)),
    }], temperature=0.3)


def ask(question: str) -> dict:
    """问答主入口：返回答案、意图、对齐人物与证据，全部可回溯。"""
    persons = match_persons(question)
    intent = _detect_intent(question, persons)
    evidence = _retrieve(persons, intent)

    used_llm = False
    answer = _compose_llm(question, evidence)
    if answer:
        used_llm = True
    else:
        answer = _compose_local(question, persons, evidence)

    return {
        "question": question,
        "engine": "llm" if used_llm else "local",
        "intent": intent,
        "persons": persons,
        "answer": answer,
        "evidence": evidence,
    }
