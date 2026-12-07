"""安全解析用户上传的纯文本、DOCX 和文本型 PDF。"""

from __future__ import annotations

from io import BytesIO
from pathlib import Path


ALLOWED_EXTENSIONS = {".txt", ".docx", ".pdf"}
MAX_UPLOAD_BYTES = 10 * 1024 * 1024


class DocumentImportError(ValueError):
    pass


def _decode_txt(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            pass
    raise DocumentImportError("TXT 编码无法识别，请转换为 UTF-8 或 GB18030")


def _read_docx(data: bytes) -> str:
    try:
        from docx import Document as DocxDocument
    except ImportError as exc:
        raise DocumentImportError("服务器尚未安装 python-docx") from exc
    try:
        document = DocxDocument(BytesIO(data))
    except Exception as exc:
        raise DocumentImportError("DOCX 文件损坏或格式无效") from exc
    blocks = [paragraph.text for paragraph in document.paragraphs if paragraph.text.strip()]
    for table in document.tables:
        for row in table.rows:
            value = "\t".join(cell.text.strip() for cell in row.cells)
            if value.strip():
                blocks.append(value)
    return "\n".join(blocks)


def _read_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise DocumentImportError("服务器尚未安装 pypdf") from exc
    try:
        reader = PdfReader(BytesIO(data))
        if reader.is_encrypted:
            raise DocumentImportError("暂不支持加密 PDF")
        text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages)
    except DocumentImportError:
        raise
    except Exception as exc:
        raise DocumentImportError("PDF 文件损坏或无法解析") from exc
    if not text.strip():
        raise DocumentImportError("PDF 未提取到文字；扫描版 PDF 需要先进行 OCR")
    return text


def extract_uploaded_text(filename: str, data: bytes) -> tuple[str, str]:
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_EXTENSIONS:
        raise DocumentImportError("仅支持 TXT、DOCX 和 PDF 文件")
    if not data:
        raise DocumentImportError("上传文件为空")
    if len(data) > MAX_UPLOAD_BYTES:
        raise DocumentImportError("文件不能超过 10 MB")
    if suffix == ".txt":
        text = _decode_txt(data)
    elif suffix == ".docx":
        text = _read_docx(data)
    else:
        text = _read_pdf(data)
    text = text.replace("\x00", "").strip()
    if not text:
        raise DocumentImportError("文件中没有可用正文")
    return text, suffix[1:].upper()
