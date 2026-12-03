"""关系图谱服务：以人物为中心的 BFS 展开。"""

from sqlalchemy import or_

from app.models import Person, PersonRelation


def relation_degrees() -> dict[int, int]:
    """每个人物的关联数（出边+入边去重对端）。"""
    deg: dict[int, set] = {}
    for s, t in PersonRelation.query.with_entities(
            PersonRelation.source_person_id, PersonRelation.target_person_id):
        deg.setdefault(s, set()).add(t)
        deg.setdefault(t, set()).add(s)
    return {pid: len(others) for pid, others in deg.items()}


def default_center() -> int | None:
    """度数最高的人物作为默认中心。"""
    deg = relation_degrees()
    return max(deg, key=deg.get) if deg else None


def graph(center_id: int, depth: int = 1) -> dict:
    depth = max(1, min(depth, 3))
    center = Person.query.get(center_id)
    if not center:
        return {"nodes": [], "edges": []}

    nodes: dict[int, Person] = {center_id: center}
    edges: dict[tuple, PersonRelation] = {}
    frontier = [center_id]
    for _ in range(depth):
        rels = (PersonRelation.query
                .filter(or_(PersonRelation.source_person_id.in_(frontier),
                            PersonRelation.target_person_id.in_(frontier)))
                .all())
        nxt = []
        for r in rels:
            edges[(r.source_person_id, r.target_person_id, r.relation_type)] = r
            for pid in (r.source_person_id, r.target_person_id):
                if pid not in nodes:
                    p = Person.query.get(pid)
                    if p:
                        nodes[pid] = p
                        nxt.append(pid)
        frontier = nxt
        if not frontier:
            break

    deg = relation_degrees()
    return {
        "nodes": [{"id": p.person_id, "name": p.name,
                   "dynasty": p.dynasty.dynasty_name if p.dynasty else None,
                   "degree": deg.get(p.person_id, 0)}
                  for p in nodes.values()],
        "edges": [{"source": r.source_person_id, "target": r.target_person_id,
                   "relation": r.relation_type, "confidence": r.confidence}
                  for r in edges.values()],
    }
