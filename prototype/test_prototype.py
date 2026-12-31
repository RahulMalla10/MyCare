import json
import re
import unittest
from pathlib import Path
from unittest.mock import patch

from approaches import (
    fts_rag,
    naive_rag,
    read_entries,
    read_facts,
    read_pages,
    read_questions,
    structured_rag,
    whole_corpus_evidence,
)

ROOT = Path(__file__).resolve().parent


class PrototypeEvidenceTests(unittest.TestCase):
    def test_facts_have_exact_schema_and_verbatim_page_snippets(self):
        required = {
            "id", "category", "label", "value", "unit", "event_date",
            "document", "page", "snippet", "statement_type", "source_type",
            "review_status",
        }
        for fact in read_facts():
            self.assertEqual(set(fact), required, fact["id"])
            page_file = ROOT / "data/pages" / f"{Path(fact['document']).stem}.json"
            pages = json.loads(page_file.read_text())["pages"]
            page_text = next(page["text"] for page in pages if page["page"] == fact["page"])
            self.assertIn(fact["snippet"], page_text, fact["id"])

        categories = {fact["category"] for fact in read_facts()}
        self.assertTrue({"reason", "admission", "vaccination", "vaccine", "lab", "measurement"} <= categories)

    def test_all_approaches_include_seeded_patient_entries_and_standard_citations(self):
        with patch("approaches.embedding", return_value=(1.0,)):
            approach_a = naive_rag("What did I say about my daily habits?", "mock://embedding", k=1)
        approach_b = structured_rag("What did I say about my daily habits?")
        approach_c = whole_corpus_evidence()
        expected_entry_ids = {entry["id"] for entry in read_entries()}

        for evidence in (approach_a, approach_b, approach_c):
            patient_items = [item for item in evidence if item["source_type"] == "PATIENT_ENTERED"]
            self.assertEqual({item["patient_entry_id"] for item in patient_items}, expected_entry_ids)
            self.assertTrue(all(
                re.fullmatch(r"E\d{3}", item["citation_id"])
                for item in evidence
            ))

    def test_whole_corpus_control_contains_every_page_without_budget_trimming(self):
        expected = {
            (document["document"], page["page"], page["text"])
            for document, _ in read_pages()
            for page in document["pages"]
        }
        actual = {
            (item["document"], item["page"], item["text"])
            for item in whole_corpus_evidence()
            if item["source_type"] == "DOCUMENT_EXTRACTED"
        }
        self.assertEqual(actual, expected)

    def test_fts5_or_query_retrieves_allergy_source(self):
        evidence = fts_rag("What am I allergic to?", k=10)
        documents = {
            item.get("document") for item in evidence
            if item["source_type"] == "DOCUMENT_EXTRACTED"
        }
        self.assertIn("01_visit_note_2026-02-10.pdf", documents)


if __name__ == "__main__":
    unittest.main()
