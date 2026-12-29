"""用户文献上传、预览与入库接口测试。"""

from __future__ import annotations

from io import BytesIO
import sys
import unittest
from pathlib import Path

from docx import Document as DocxDocument
from pypdf import PdfWriter


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app, db  # noqa: E402
from app.models import Document, Dynasty  # noqa: E402


class TestConfig:
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024


class DocumentUploadTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add(Dynasty(dynasty_id=1, dynasty_name="唐"))
        db.session.commit()
        self.client = self.app.test_client()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_txt_preview_and_document_creation_without_dynasty(self):
        preview = self.client.post("/api/v1/documents/preview", data={
            "file": (BytesIO("司马迁作《史记》。".encode()), "史记节选.txt")
        })
        self.assertEqual(preview.status_code, 200)
        parsed = preview.get_json()
        self.assertEqual(parsed["title"], "史记节选")
        self.assertEqual(parsed["document_type"], "TXT")

        created = self.client.post("/api/v1/documents", json={
            "title": parsed["title"], "content": parsed["content"], "dynasty_id": None
        })
        self.assertEqual(created.status_code, 201)
        self.assertIsNone(created.get_json()["dynasty"])
        self.assertEqual(Document.query.count(), 1)
        duplicate = self.client.post("/api/v1/documents", json={
            "title": parsed["title"], "content": parsed["content"]
        })
        self.assertEqual(duplicate.status_code, 409)

    def test_docx_preview_extracts_paragraphs(self):
        document = DocxDocument()
        document.add_paragraph("班固撰《汉书》。")
        data = BytesIO()
        document.save(data)
        data.seek(0)
        response = self.client.post("/api/v1/documents/preview", data={
            "file": (data, "汉书节选.docx")
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("班固", response.get_json()["content"])

    def test_scanned_or_blank_pdf_is_rejected_with_ocr_message(self):
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        data = BytesIO()
        writer.write(data)
        data.seek(0)
        response = self.client.post("/api/v1/documents/preview", data={
            "file": (data, "扫描件.pdf")
        })
        self.assertEqual(response.status_code, 400)
        self.assertIn("OCR", response.get_json()["message"])

    def test_user_can_add_a_new_dynasty(self):
        response = self.client.post("/api/v1/dynasties", json={
            "dynasty_name": "汉", "start_year": -202, "end_year": 220
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["dynasty_name"], "汉")


if __name__ == "__main__":
    unittest.main()
