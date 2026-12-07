"""长文本按句分块与坐标保留测试。"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.nlp.preprocessing import (  # noqa: E402
    mask_corpus_metadata,
    sentence_chunks,
    sentence_spans,
    split_sentences,
)


class TextChunkingTest(unittest.TestCase):
    def test_chunks_keep_sentences_offsets_and_one_sentence_overlap(self):
        text = "李白作诗。杜甫来访。二人同游赤壁。苏轼随后至。"
        spans = sentence_spans(text)
        chunks = sentence_chunks(text, [4, 4, 6, 5], max_tokens=10, overlap_sentences=1)
        self.assertEqual([text[a:b] for a, b in spans], [
            "李白作诗。", "杜甫来访。", "二人同游赤壁。", "苏轼随后至。"
        ])
        self.assertEqual(chunks[0]["text"], "李白作诗。杜甫来访。")
        self.assertTrue(chunks[1]["text"].startswith("杜甫来访。"))
        for chunk in chunks:
            self.assertEqual(text[chunk["start"]:chunk["end"]], chunk["text"])

    def test_oversized_sentence_is_left_whole_for_tokenizer_windows(self):
        text = "李白" * 300 + "。杜甫至。"
        chunks = sentence_chunks(text, [601, 4], max_tokens=510, overlap_sentences=1)
        self.assertEqual(chunks[0]["text"], "李白" * 300 + "。")
        self.assertEqual(chunks[1]["text"], "杜甫至。")

    def test_metadata_is_masked_without_changing_offsets(self):
        text = "李白作诗。\n\n【出处】宋史/卷126\n杜甫来访。\n【存疑】出处待核"
        cleaned = mask_corpus_metadata(text)
        self.assertEqual(len(cleaned), len(text))
        self.assertNotIn("宋史", cleaned)
        self.assertNotIn("出处待核", cleaned)
        self.assertEqual(cleaned.index("杜甫"), text.index("杜甫"))

    def test_sentence_split_keeps_semicolon_newline_and_closing_quote(self):
        text = "太宗曰：「善；可行。」\n遂命李靖出师。末尾附记"
        self.assertEqual(split_sentences(text), [
            "太宗曰：「善；可行。」",
            "遂命李靖出师。末尾附记",
        ])


if __name__ == "__main__":
    unittest.main()
