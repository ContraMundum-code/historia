"""Model-backed NER/RE wrapper tests without loading SikuBERT."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app  # noqa: E402
from app.nlp.model_runtime import ModelUnavailableError  # noqa: E402
from app.nlp.ner import extract_entities  # noqa: E402
from app.nlp.relation_extraction import extract_relations  # noqa: E402


class TestConfig:
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    RELATION_CONFIDENCE_THRESHOLD = 0.5


class FakeRuntime:
    def predict_entities(self, text):
        return [{"name": "李白", "start": 0, "end": 2, "type": "PER", "ner_confidence": 0.9}]

    def predict_relation(self, text, entity_a, entity_b):
        return {
            "relation_type": "朋友",
            "confidence": 0.8,
            "probabilities": {"朋友": 0.8, "无关系": 0.2},
        }


class ModelInferencePipelineTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)

    def test_ner_wrapper_uses_lazy_runtime(self):
        with patch("app.nlp.ner.get_model_runtime", return_value=FakeRuntime()):
            result = extract_entities("李白作诗")
        self.assertEqual(result[0]["name"], "李白")
        self.assertEqual(result[0]["start"], 0)

    def test_relation_wrapper_skips_same_resolved_person(self):
        entities = [
            {"name": "李白", "start": 0, "end": 2, "person_id": 1},
            {"name": "太白", "start": 3, "end": 5, "person_id": 1},
        ]
        with self.app.app_context(), patch(
            "app.nlp.relation_extraction.get_model_runtime", return_value=FakeRuntime()
        ):
            result = extract_relations("李白，太白", entities)
        self.assertEqual(result, [])

    def test_relation_wrapper_returns_ids_spans_and_probabilities(self):
        entities = [
            {"name": "李白", "start": 0, "end": 2, "person_id": 1},
            {"name": "杜甫", "start": 3, "end": 5, "person_id": 2},
        ]
        with self.app.app_context(), patch(
            "app.nlp.relation_extraction.get_model_runtime", return_value=FakeRuntime()
        ):
            result = extract_relations("李白与杜甫", entities)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["relation_type"], "朋友")
        self.assertEqual(result[0]["source_person_id"], 1)
        self.assertEqual(result[0]["target_person_id"], 2)
        self.assertEqual(result[0]["source_span"], [0, 2])

    def test_route_returns_503_when_model_bundle_is_unavailable(self):
        with patch(
            "app.nlp.extract_entities",
            side_effect=ModelUnavailableError("missing bundle"),
        ):
            response = self.app.test_client().post(
                "/api/v1/nlp/extract", json={"text": "李白", "tasks": ["ner"]}
            )
        self.assertEqual(response.status_code, 503)
        self.assertEqual(response.get_json()["error"], "model_unavailable")


if __name__ == "__main__":
    unittest.main()
