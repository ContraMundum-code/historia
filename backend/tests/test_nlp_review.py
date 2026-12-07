"""人工审核入库接口回归测试。"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app, db  # noqa: E402
from app.models import ExtractionRecord, Person, PersonRelation  # noqa: E402


class TestConfig:
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False


class NlpReviewTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()
        db.session.add_all([Person(person_id=141, name="李皋"), Person(person_id=343, name="曹王")])
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_review_records_all_accepted_results_but_skips_no_relation(self):
        response = self.app.test_client().post("/api/v1/nlp/review", json={
            "input_text": "李皋字子兰，曹王明玄孙。",
            "entities": [{"name": "李皋", "person_id": 141}],
            "relations": [{
                "source_person_id": 141,
                "target_person_id": 343,
                "relation_type": "无关系",
                "evidence_text": "李皋字子兰，曹王明玄孙。",
            }],
            "events": [],
        })
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["saved"]["relations"], 0)
        self.assertEqual(PersonRelation.query.count(), 0)
        record = ExtractionRecord.query.one()
        self.assertEqual(record.review_status, "approved")
        self.assertEqual(json.loads(record.extracted_result)["entities"][0]["person_id"], 141)

    def test_review_inserts_relation_once(self):
        payload = {
            "input_text": "李皋与曹王同游。",
            "entities": [],
            "relations": [{
                "source_person_id": 141,
                "target_person_id": 343,
                "relation_type": "家族",
                "confidence": 0.9,
                "evidence_text": "李皋与曹王同游。",
            }],
            "events": [],
        }
        client = self.app.test_client()
        self.assertEqual(client.post("/api/v1/nlp/review", json=payload).status_code, 201)
        second = client.post("/api/v1/nlp/review", json=payload)
        self.assertEqual(second.status_code, 201)
        self.assertEqual(PersonRelation.query.count(), 1)
        self.assertIn("已存在", second.get_json()["skipped"][0])


if __name__ == "__main__":
    unittest.main()
