"""Regression checks on the notebook corpus and the Flask search routes."""
import re
import unittest

import faiss
import numpy as np

from app import DATA, app, encoder, library


class PassageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = app.test_client()

    def test_windows_and_context(self):
        passages, pages, _, _ = library
        for row in passages[passages.book_id.str.startswith("hp-")].itertuples():
            text = pages.loc[row.book_id, row.pdf_page]
            self.assertEqual(text[row.start:row.end], row.passage)
            self.assertTrue(row.start == 0 or text[row.start - 1].isspace())
            self.assertTrue(row.end == len(text) or text[row.end].isspace())
        page = passages[(passages.book_id == "hp-4") & (passages.pdf_page == 411)]
        row = page.iloc[-1]
        url = f"/api/books/hp-4/passages/{row.name}"
        data = self.client.get(url, query_string={"release": DATA.name}).get_json()
        self.assertEqual(data["passage"], row.passage)
        self.assertEqual(data["following"]["location"], "PDF page 412")
        self.assertTrue(pages.loc["hp-4", 412].startswith(data["following"]["text"].rstrip("…")))
        self.assertEqual(self.client.get(url + "?release=stale").status_code, 409)
        first = passages[passages.book_id == "hp-2"].iloc[0]
        data = self.client.get(f"/api/books/hp-2/passages/{first.name}").get_json()
        self.assertIsNone(data["previous"])

    def test_exact_name_both_indexes(self):
        for mode in ("flat", "hnsw"):
            result = self.client.post("/api/search", json={"query": "hermione", "mode": mode,
                                                           "book_id": "hp-3"}).get_json()
            self.assertTrue(result["results"])
            for hit in result["results"]:
                self.assertEqual(hit["book_id"], "hp-3")
                self.assertRegex(hit["text"], re.compile(r"\bHermione\b", re.I))

    def test_questions_return_faiss_top_five_in_order(self):
        query = "What does the Mirror of Erised show someone who looks into it?"
        vec = encoder.encode([query], convert_to_numpy=True).astype("float32")
        faiss.normalize_L2(vec)
        for mode, index in (("flat", library[2]), ("hnsw", library[3])):
            scores, ids = index.search(vec, 5)
            hits = self.client.post("/api/search", json={"query": query, "mode": mode}).get_json()["results"]
            self.assertEqual([hit["id"] for hit in hits], ids[0].tolist())
            np.testing.assert_allclose([hit["score"] for hit in hits], scores[0], atol=1e-6)

    def test_missing_name_returns_no_mentions(self):
        result = self.client.post("/api/search", json={"query": "Qxzrqv", "book_id": "hp-1"}).get_json()
        self.assertEqual(result["results"], [])


if __name__ == "__main__":
    unittest.main()
