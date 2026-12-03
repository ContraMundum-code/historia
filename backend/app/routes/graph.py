"""关系图谱接口。"""

from flask import Blueprint, jsonify, request

from app.services import graph_service

graph_bp = Blueprint("graph", __name__)


@graph_bp.get("/graph")
def graph():
    """GET /graph?person_id=3767&depth=2 → {nodes, edges}
    person_id 缺省时取关系度数最高的人物。"""
    person_id = request.args.get("person_id", type=int)
    if person_id is None:
        person_id = graph_service.default_center()
        if person_id is None:
            return jsonify({"nodes": [], "edges": []})
    depth = request.args.get("depth", default=1, type=int)
    result = graph_service.graph(person_id, depth)
    result["person_id"] = person_id
    result["depth"] = depth
    return jsonify(result)
