"""人物实体消歧：将 NER 提及对齐到数据库中的规范人物 ID。

本模块位于 NER 与关系分类之间，只依赖数据库词典和上下文规则，不加载训练模型。
唯一候选直接对齐；重名候选只有在分数和领先幅度均达标时才对齐，否则保留为未决。
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import and_, or_

from app import db
from app.models import Person, PersonAlias, PersonRelation


DEFAULT_SCORE_THRESHOLD = 0.65
DEFAULT_MARGIN_THRESHOLD = 0.12
MAX_CANDIDATES = 8
COREFERENCE_MAX_DISTANCE = 180


@dataclass
class _Candidate:
    person: Person
    matched_by: set[str] = field(default_factory=set)
    base_score: float = 0.0
    score: float = 0.0
    evidence: list[str] = field(default_factory=list)

    @property
    def person_id(self) -> int:
        return self.person.person_id


def _add_candidate(
    candidates: dict[int, _Candidate],
    person: Person,
    match_type: str,
    base_score: float,
) -> None:
    candidate = candidates.setdefault(person.person_id, _Candidate(person=person))
    candidate.matched_by.add(match_type)
    candidate.base_score = max(candidate.base_score, base_score)


def _recall_candidates(mention: str) -> list[_Candidate]:
    """按规范名、字、号及别名精确召回候选人物。"""
    mention = (mention or "").strip()
    if not mention:
        return []

    candidates: dict[int, _Candidate] = {}
    for person in Person.query.filter(Person.name == mention).all():
        _add_candidate(candidates, person, "canonical_name", 0.60)

    for person in Person.query.filter(
        or_(Person.courtesy_name == mention, Person.pseudonym == mention)
    ).all():
        match_type = "courtesy_name" if person.courtesy_name == mention else "pseudonym"
        _add_candidate(candidates, person, match_type, 0.54)

    alias_rows = (
        db.session.query(PersonAlias, Person)
        .join(Person, Person.person_id == PersonAlias.person_id)
        .filter(PersonAlias.alias_name == mention)
        .all()
    )
    for alias, person in alias_rows:
        alias_type = alias.alias_type or "未分类"
        _add_candidate(candidates, person, f"alias:{alias_type}", 0.54)

    return sorted(candidates.values(), key=lambda item: item.person_id)[:MAX_CANDIDATES]


def _split_terms(value: str | None) -> list[str]:
    if not value:
        return []
    return [term for term in re.split(r"[\s,，、;/；|]+", value) if len(term) >= 2]


def _related_anchors(candidate_ids: set[int], anchor_ids: set[int]) -> dict[int, set[int]]:
    """批量查询候选人物与段内唯一人物之间的既有关系。"""
    if not candidate_ids or not anchor_ids:
        return {}
    rows = PersonRelation.query.filter(
        or_(
            and_(
                PersonRelation.source_person_id.in_(candidate_ids),
                PersonRelation.target_person_id.in_(anchor_ids),
            ),
            and_(
                PersonRelation.target_person_id.in_(candidate_ids),
                PersonRelation.source_person_id.in_(anchor_ids),
            ),
        )
    ).all()
    related: dict[int, set[int]] = defaultdict(set)
    for relation in rows:
        if relation.source_person_id in candidate_ids:
            related[relation.source_person_id].add(relation.target_person_id)
        if relation.target_person_id in candidate_ids:
            related[relation.target_person_id].add(relation.source_person_id)
    return related


def _score_candidate(
    candidate: _Candidate,
    mention: str,
    text: str,
    related_anchor_ids: set[int],
) -> None:
    person = candidate.person
    score = candidate.base_score
    evidence: list[str] = []

    contextual_names = [person.name, person.courtesy_name, person.pseudonym]
    contextual_names = [name for name in contextual_names if name and name != mention and name in text]
    if contextual_names:
        score += 0.16
        evidence.append(f"上下文称谓:{'/'.join(contextual_names[:2])}")

    dynasty_name = person.dynasty.dynasty_name if person.dynasty else None
    if dynasty_name and dynasty_name in text:
        score += 0.12
        evidence.append(f"朝代:{dynasty_name}")

    occupation_hits = [term for term in _split_terms(person.occupation) if term in text]
    if occupation_hits:
        score += 0.08
        evidence.append(f"身份官职:{'/'.join(occupation_hits[:2])}")

    year_hits = [
        str(year)
        for year in (person.birth_year, person.death_year)
        if year is not None and str(year) in text
    ]
    if year_hits:
        score += 0.08
        evidence.append(f"年代:{'/'.join(year_hits)}")

    if related_anchor_ids:
        bonus = min(0.20, 0.12 + 0.04 * (len(related_anchor_ids) - 1))
        score += bonus
        anchors = "/".join(str(person_id) for person_id in sorted(related_anchor_ids))
        evidence.append(f"段内人物关系:{anchors}")

    candidate.score = min(score, 1.0)
    candidate.evidence = evidence


def _candidate_payload(candidate: _Candidate) -> dict:
    person = candidate.person
    return {
        "person_id": person.person_id,
        "canonical_name": person.name,
        "dynasty": person.dynasty.dynasty_name if person.dynasty else None,
        "birth_year": person.birth_year,
        "death_year": person.death_year,
        "occupation": person.occupation,
        "score": round(candidate.score, 4),
        "matched_by": sorted(candidate.matched_by),
        "evidence": candidate.evidence,
    }


def resolve_entities(
    text: str,
    entities: list[dict],
    *,
    score_threshold: float = DEFAULT_SCORE_THRESHOLD,
    margin_threshold: float = DEFAULT_MARGIN_THRESHOLD,
) -> list[dict]:
    """把 NER 提及映射到人物 ID，并保留候选和置信信息。"""
    text = text or ""
    recalled = [_recall_candidates(entity.get("name", "")) for entity in entities]

    # 唯一候选是可靠锚点。关系图谱只帮助其他重名提及，不循环自我强化。
    anchor_ids = {items[0].person_id for items in recalled if len(items) == 1}
    ambiguous_ids = {candidate.person_id for items in recalled if len(items) > 1 for candidate in items}
    relation_context = _related_anchors(ambiguous_ids, anchor_ids)

    resolved: list[dict] = []
    for entity, candidates in zip(entities, recalled):
        output = dict(entity)
        mention = (entity.get("name") or "").strip()

        if not candidates:
            output.update(
                person_id=None,
                canonical_name=None,
                resolution_status="unresolved_no_match",
                resolution_confidence=0.0,
                candidates=[],
            )
            resolved.append(output)
            continue

        if len(candidates) == 1:
            candidate = candidates[0]
            candidate.score = 1.0
            candidate.evidence = ["唯一词典候选"]
            output.update(
                person_id=candidate.person_id,
                canonical_name=candidate.person.name,
                resolution_status="resolved_unique",
                resolution_confidence=1.0,
                candidates=[_candidate_payload(candidate)],
            )
            resolved.append(output)
            continue

        for candidate in candidates:
            related = relation_context.get(candidate.person_id, set()) - {candidate.person_id}
            _score_candidate(candidate, mention, text, related)
        candidates.sort(key=lambda item: (-item.score, item.person_id))

        top, runner_up = candidates[0], candidates[1]
        margin = top.score - runner_up.score
        is_resolved = top.score >= score_threshold and margin >= margin_threshold
        output.update(
            person_id=top.person_id if is_resolved else None,
            canonical_name=top.person.name if is_resolved else None,
            resolution_status="resolved_context" if is_resolved else "unresolved_ambiguous",
            resolution_confidence=round(top.score if is_resolved else max(0.0, margin), 4),
            candidates=[_candidate_payload(candidate) for candidate in candidates],
        )
        resolved.append(output)

    # 史传常在全名出现后省略姓氏，如“朱熹……熹曰”。只在附近存在
    # 唯一的规范名后缀匹配时回指，多个候选时仍保持未决。
    anchors_by_person = defaultdict(list)
    for item in resolved:
        if item.get("person_id") is not None:
            anchors_by_person[item["person_id"]].append(item)

    for item in resolved:
        mention = (item.get("name") or "").strip()
        if item.get("resolution_status") != "unresolved_no_match" or not (1 <= len(mention) <= 2):
            continue
        position = item.get("start")
        matches = []
        for person_id, anchors in anchors_by_person.items():
            canonical_name = anchors[0].get("canonical_name") or ""
            if canonical_name == mention or not canonical_name.endswith(mention):
                continue
            distances = [
                abs(position - anchor.get("start"))
                for anchor in anchors
                if isinstance(position, int) and isinstance(anchor.get("start"), int)
            ]
            if distances and min(distances) <= COREFERENCE_MAX_DISTANCE:
                matches.append((person_id, canonical_name, min(distances), anchors[0]))
        if len(matches) != 1:
            continue
        person_id, canonical_name, distance, anchor = matches[0]
        candidate = dict(anchor.get("candidates", [{}])[0])
        candidate["score"] = 0.85
        candidate["matched_by"] = sorted(
            set(candidate.get("matched_by", [])) | {"context_coreference"}
        )
        candidate["evidence"] = [f"附近全名:{canonical_name}", f"字符距离:{distance}"]
        item.update(
            person_id=person_id,
            canonical_name=canonical_name,
            resolution_status="resolved_coreference",
            resolution_confidence=0.85,
            candidates=[candidate],
        )

    return resolved
