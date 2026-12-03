"""文献接口。"""

from flask import Blueprint, jsonify, request

from app.models import Document

document_bp = Blueprint("document", __name__)


@document_bp.get("/documents")
def list_documents():
    """文献列表。筛选：q（标题）/book（书名前缀）/dynasty_id；分页。"""
    q = Document.query
    kw = request.args.get("q", "").strip()
    if kw:
        q = q.filter(Document.title.contains(kw))
    book = request.args.get("book", "").strip()
    if book:
        q = q.filter(Document.title.startswith(book))
    dynasty_id = request.args.get("dynasty_id", type=int)
    if dynasty_id:
        q = q.filter(Document.dynasty_id == dynasty_id)

    page = max(1, request.args.get("page", 1, type=int))
    per_page = min(100, max(1, request.args.get("per_page", 20, type=int)))
    total = q.count()
    items = (q.order_by(Document.document_id)
             .offset((page - 1) * per_page).limit(per_page).all())
    return jsonify({
        "items": [{"document_id": d.document_id, "title": d.title,
                   "author": d.author,
                   "dynasty": d.dynasty.dynasty_name if d.dynasty else None,
                   "document_type": d.document_type,
                   "chars": len(d.content or ""),
                   "source_url": d.source_url} for d in items],
        "total": total, "page": page, "per_page": per_page})


@document_bp.get("/documents/<int:document_id>")
def get_document(document_id: int):
    d = Document.query.get(document_id)
    if not d:
        return jsonify({"error": "document not found"}), 404
    return jsonify({
        "document_id": d.document_id, "title": d.title, "author": d.author,
        "dynasty": d.dynasty.dynasty_name if d.dynasty else None,
        "document_type": d.document_type, "content": d.content,
        "source_url": d.source_url,
    })
