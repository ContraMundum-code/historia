"""图谱智能问答接口：AI 能力的下游应用。"""

from flask import Blueprint, jsonify, request

from app.services import llm_client, qa_service

qa_bp = Blueprint("qa", __name__)

_MAX_QUESTION_LEN = 500


@qa_bp.post("/qa/ask")
def ask():
    """POST /qa/ask  JSON: {"question": "..."}

    返回 {question, engine, intent, persons, answer, evidence}：
    answer 为自然语言答案，evidence 为答案所依据、可回溯到原文的结构化证据。
    """
    data = request.get_json(silent=True) or {}
    question = (data.get("question") or "").strip()
    if not question:
        return jsonify({"error": "question 不能为空"}), 400
    if len(question) > _MAX_QUESTION_LEN:
        return jsonify({"error": f"question 长度不能超过 {_MAX_QUESTION_LEN} 字"}), 400
    return jsonify(qa_service.ask(question))


@qa_bp.get("/qa/health")
def health():
    """GET /qa/health → {"llm_configured": true/false}，便于前端展示当前引擎状态。"""
    return jsonify({"llm_configured": llm_client.configured()})
