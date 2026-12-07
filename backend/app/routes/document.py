"""文献接口。"""

from datetime import datetime
from pathlib import Path

from flask import Blueprint, jsonify, request

from app import db
from app.models import Document, Dynasty
from app.services.document_import import DocumentImportError, extract_uploaded_text

document_bp = Blueprint("document", __name__)


def _payload(document: Document, include_content: bool = True) -> dict:
    result = {
        "document_id": document.document_id,
        "title": document.title,
        "author": document.author,
        "dynasty_id": document.dynasty_id,
        "dynasty": document.dynasty.dynasty_name if document.dynasty else None,
        "document_type": document.document_type,
        "chars": len(document.content or ""),
        "source_url": document.source_url,
    }
    if include_content:
        result["content"] = document.content
    return result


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
        "items": [_payload(d, include_content=False) for d in items],
        "total": total, "page": page, "per_page": per_page})


@document_bp.get("/documents/<int:document_id>")
def get_document(document_id: int):
    d = Document.query.get(document_id)
    if not d:
        return jsonify({"error": "document not found"}), 404
    return jsonify(_payload(d))


@document_bp.post("/documents/preview")
def preview_document():
    upload = request.files.get("file")
    if upload is None:
        return jsonify({"error": "missing_file", "message": "请选择上传文件"}), 400
    try:
        content, document_type = extract_uploaded_text(upload.filename or "", upload.read())
    except DocumentImportError as exc:
        return jsonify({"error": "invalid_file", "message": str(exc)}), 400
    return jsonify({
        "filename": upload.filename,
        "title": Path(upload.filename or "未命名文献").stem[:255],
        "document_type": document_type,
        "content": content,
        "chars": len(content),
    })


@document_bp.post("/documents")
def create_document():
    payload = request.get_json(silent=True) or {}
    title = str(payload.get("title") or "").strip()
    content = str(payload.get("content") or "").strip()
    if not title or not content:
        return jsonify({"error": "invalid_document", "message": "标题和正文不能为空"}), 400
    if len(title) > 255:
        return jsonify({"error": "invalid_document", "message": "标题不能超过 255 字"}), 400
    dynasty_id = payload.get("dynasty_id")
    if dynasty_id not in (None, ""):
        try:
            dynasty_id = int(dynasty_id)
        except (TypeError, ValueError):
            return jsonify({"error": "invalid_dynasty", "message": "朝代 ID 无效"}), 400
        if db.session.get(Dynasty, dynasty_id) is None:
            return jsonify({"error": "invalid_dynasty", "message": "所选朝代不存在"}), 400
    else:
        dynasty_id = None
    duplicate = Document.query.filter_by(title=title, content=content).first()
    if duplicate:
        return jsonify({
            "error": "duplicate_document",
            "message": "相同标题和正文的文献已经存在",
            "document_id": duplicate.document_id,
        }), 409
    document = Document(
        title=title,
        author=str(payload.get("author") or "").strip()[:100] or None,
        dynasty_id=dynasty_id,
        document_type=str(payload.get("document_type") or "用户上传").strip()[:50],
        content=content,
        source_url=str(payload.get("source_url") or "").strip()[:500] or None,
        upload_time=datetime.now(),
    )
    db.session.add(document)
    db.session.commit()
    return jsonify(_payload(document)), 201
