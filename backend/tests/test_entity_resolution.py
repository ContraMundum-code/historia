"""实体消歧与 NLP 路由的 SQLite 回归测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app import create_app, db  # noqa: E402
from app.models import Dynasty, Person, PersonAlias, PersonRelation  # noqa: E402
from app.nlp.entity_resolution import resolve_entities  # noqa: E402


class TestConfig:
    TESTING = True
    SQLALCHEMY_DATABASE_URI = "sqlite:///:memory:"
    SQLALCHEMY_TRACK_MODIFICATIONS = False


class EntityResolutionTest(unittest.TestCase):
    def setUp(self):
        self.app = create_app(TestConfig)
        self.context = self.app.app_context()
        self.context.push()
        db.create_all()

        tang = Dynasty(dynasty_id=1, dynasty_name="唐")
        song = Dynasty(dynasty_id=2, dynasty_name="宋")
        db.session.add_all([tang, song])
        db.session.add_all(
            [
                Person(person_id=1, name="李太白", courtesy_name="太白", dynasty=tang),
                Person(person_id=2, name="宋甲", dynasty=song, occupation="尚书"),
                Person(person_id=3, name="唐乙", dynasty=tang, occupation="刺史"),
                Person(person_id=4, name="苏轼", courtesy_name="子瞻", dynasty=song),
            ]
        )
        db.session.add_all(
            [
                PersonAlias(person_id=1, alias_name="李白", alias_type="姓名"),
                PersonAlias(person_id=2, alias_name="文正", alias_type="谥号"),
                PersonAlias(person_id=3, alias_name="文正", alias_type="谥号"),
                PersonAlias(person_id=4, alias_name="东坡", alias_type="号"),
            ]
        )
        db.session.add(
            PersonRelation(source_person_id=2, target_person_id=4, relation_type="合作")
        )
        db.session.commit()

    def tearDown(self):
        db.session.remove()
        db.drop_all()
        self.context.pop()

    def test_unique_alias_is_resolved_directly(self):
        result = resolve_entities("李白作诗", [{"name": "李白", "start": 0, "end": 2}])[0]
        self.assertEqual(result["person_id"], 1)
        self.assertEqual(result["canonical_name"], "李太白")
        self.assertEqual(result["resolution_status"], "resolved_unique")
        self.assertEqual(result["resolution_confidence"], 1.0)

    def test_dynasty_context_resolves_ambiguous_alias(self):
        result = resolve_entities("宋文正任尚书", [{"name": "文正"}])[0]
        self.assertEqual(result["person_id"], 2)
        self.assertEqual(result["resolution_status"], "resolved_context")
        self.assertIn("朝代:宋", result["candidates"][0]["evidence"])

    def test_relation_to_unique_anchor_resolves_ambiguous_alias(self):
        entities = [{"name": "文正"}, {"name": "东坡"}]
        result = resolve_entities("文正与东坡同游", entities)[0]
        self.assertEqual(result["person_id"], 2)
        self.assertTrue(any(item.startswith("段内人物关系:") for item in result["candidates"][0]["evidence"]))

    def test_ambiguous_alias_without_context_stays_unresolved(self):
        result = resolve_entities("文正有名", [{"name": "文正"}])[0]
        self.assertIsNone(result["person_id"])
        self.assertEqual(result["resolution_status"], "unresolved_ambiguous")
        self.assertEqual(len(result["candidates"]), 2)

    def test_unknown_name_stays_unresolved(self):
        result = resolve_entities("某甲", [{"name": "某甲"}])[0]
        self.assertIsNone(result["person_id"])
        self.assertEqual(result["resolution_status"], "unresolved_no_match")
        self.assertEqual(result["candidates"], [])

    def test_short_name_coreference_resolves_to_nearby_full_name(self):
        entities = [
            {"name": "李白", "start": 0, "end": 2},
            {"name": "白", "start": 8, "end": 9},
        ]
        result = resolve_entities("李白作诗，既而白复饮。", entities)
        self.assertEqual(result[1]["person_id"], 1)
        self.assertEqual(result[1]["canonical_name"], "李太白")
        self.assertEqual(result[1]["resolution_status"], "resolved_coreference")

    def test_short_name_coreference_does_not_force_ambiguous_anchor(self):
        db.session.add(Person(person_id=5, name="杜白"))
        db.session.commit()
        entities = [
            {"name": "李白", "start": 0, "end": 2},
            {"name": "杜白", "start": 4, "end": 6},
            {"name": "白", "start": 8, "end": 9},
        ]
        result = resolve_entities("李白与杜白同席，白复饮。", entities)
        self.assertIsNone(result[2]["person_id"])
        self.assertEqual(result[2]["resolution_status"], "unresolved_no_match")

    def test_route_resolves_entities_before_relation_extraction(self):
        captured = {}

        def fake_relations(text, entities):
            captured["entities"] = entities
            return []

        with (
            patch("app.nlp.extract_entities", return_value=[{"name": "李白", "start": 0, "end": 2}]),
            patch("app.nlp.extract_relations", side_effect=fake_relations),
        ):
            response = self.app.test_client().post(
                "/api/v1/nlp/extract",
                json={"text": "李白作诗", "tasks": ["ner", "relation"]},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(captured["entities"][0]["person_id"], 1)
        self.assertEqual(response.get_json()["entities"][0]["resolution_status"], "resolved_unique")


if __name__ == "__main__":
    unittest.main()
