import json
import unittest
from pathlib import Path

from src.legal_evidence_extractor import extract, load_regulations


ROOT = Path(__file__).resolve().parents[1]
REGULATIONS = load_regulations(ROOT / "fixtures" / "regulations.json")


class LegalEvidenceExtractorTests(unittest.TestCase):
    def test_single_reference_matches_and_preserves_offsets(self):
        text = "某机构违反《保险法》第一百三十一条第四项。"
        result = extract(text, REGULATIONS)
        self.assertEqual(result["status"], "matched")
        record = result["records"][0]
        self.assertEqual(record["article_no"], "131(4)")
        self.assertEqual(record["basis_role"], "substantive_rule")
        self.assertEqual(text[record["evidence_start"] : record["evidence_end"]], record["evidence_text"])
        self.assertIn("合同约定以外", record["article_text"])

    def test_multiple_references_have_different_basis_roles(self):
        text = (ROOT / "fixtures" / "synthetic_penalty_multi.txt").read_text(encoding="utf-8")
        result = extract(text, REGULATIONS)
        self.assertEqual(len(result["records"]), 2)
        self.assertEqual(result["records"][0]["basis_role"], "substantive_rule")
        self.assertEqual(result["records"][1]["basis_role"], "penalty_rule")
        self.assertTrue(all(record["match_status"] == "matched" for record in result["records"]))

    def test_unknown_article_enters_review(self):
        text = (ROOT / "fixtures" / "synthetic_penalty_unmatched.txt").read_text(encoding="utf-8")
        result = extract(text, REGULATIONS)
        self.assertEqual(result["status"], "review")
        self.assertEqual(result["records"][0]["match_status"], "unmatched")
        self.assertEqual(result["records"][0]["article_text"], "")

    def test_citation_without_operational_context_enters_evidence_review(self):
        result = extract("依据《保险法》第一百七十条第一项。", REGULATIONS)
        self.assertEqual(result["records"][0]["evidence_status"], "insufficient")
        self.assertEqual(result["records"][0]["match_status"], "review_evidence")
        self.assertEqual(result["issues"][0]["type"], "review_evidence")

    def test_no_explicit_reference_is_not_forced_to_match(self):
        text = (ROOT / "fixtures" / "synthetic_penalty_missing_context.txt").read_text(encoding="utf-8")
        result = extract(text, REGULATIONS)
        self.assertEqual(result["records"], [])
        self.assertEqual(result["issues"][0]["type"], "no_reference")
        self.assertEqual(result["status"], "review")

    def test_ambiguous_versions_enter_review(self):
        ambiguous = REGULATIONS + [
            {
                "law_name": "中华人民共和国保险法",
                "version": "第二个公开样例版本",
                "article_no": "170(1)",
                "article_text": "另一版本的示例条文。",
                "source": {"type": "public_official_source", "url": "https://example.com/public-law"},
            }
        ]
        text = "依据《中华人民共和国保险法》第一百七十条第一项作出处罚。"
        result = extract(text, ambiguous)
        self.assertEqual(result["records"][0]["match_status"], "review_ambiguous")
        self.assertEqual(result["records"][0]["article_text"], "")

    def test_evidence_is_contiguous_and_offsets_are_codepoint_offsets(self):
        text = "前置说明。该行为违反《保险法》第一百三十一条第四项。后续说明。"
        result = extract(text, REGULATIONS)
        record = result["records"][0]
        self.assertEqual(record["evidence_text"], "该行为违反《保险法》第一百三十一条第四项。")
        self.assertEqual(text[record["evidence_start"] : record["evidence_end"]], record["evidence_text"])
        self.assertEqual(record["evidence_status"], "located")


if __name__ == "__main__":
    unittest.main()
