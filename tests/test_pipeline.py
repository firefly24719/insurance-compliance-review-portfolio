import copy
import hashlib
import unittest

from demos.scenarios import ROOT, LEGAL, PARTY, DOC_NO, URL, source_demo
from demos.source_traceability_agent.agent import collect, adapt, is_official
from demos.source_traceability_agent.knowledge import EvidenceStore
from demos.legal_evidence_extractor import extract, load_regulations


class SourcePipelineTests(unittest.TestCase):
    def setUp(self):
        self.html = (ROOT / "fixtures/source_document.html").read_text(encoding="utf-8")
        self.regs = load_regulations(LEGAL / "regulations.json")
        self.doc = collect(self.html, URL, PARTY, DOC_NO)

    def test_all_source_states_and_relational_join(self):
        result = source_demo()
        self.assertEqual(len(result["relations"]), 2)
        self.assertEqual(result["network_requests"], 0)

    def test_digest_covers_body_only_and_script_excluded(self):
        self.assertNotIn("not_evidence", self.doc.text)
        self.assertNotIn("首页", self.doc.text)
        self.assertEqual(self.doc.content_sha256, hashlib.sha256(self.doc.text.encode("utf-8")).hexdigest())
        self.assertFalse(self.doc.network_verified)

    def test_no_automatic_adapter_for_failed_source(self):
        doc = collect(self.html, "https://example.org/doc", PARTY, DOC_NO)
        self.assertIsNone(adapt(doc, self.regs)["legal_evidence"])

    def test_domain_boundaries(self):
        self.assertTrue(is_official(URL))
        for url in ["https://nfra.gov.cn.evil.org/a", "https://evilnfra.gov.cn/a",
                    "https://user@nfra.gov.cn/a", "http://www.nfra.gov.cn/a", "https://[invalid"]:
            self.assertFalse(is_official(url))

    def test_empty_body_fails(self):
        self.assertEqual(collect("<p>空白首页</p>", URL, PARTY, DOC_NO).status, "FAIL")

    def test_ingest_rejects_corrupted_span_and_hash(self):
        p = adapt(self.doc, self.regs)
        store = EvidenceStore(":memory:")
        try:
            bad = copy.deepcopy(p)
            bad["legal_evidence"]["records"][0]["evidence_start"] += 1
            with self.assertRaises(ValueError):
                store.ingest(bad)
            bad = copy.deepcopy(p)
            bad["source"]["content_sha256"] = "invalid"
            with self.assertRaises(ValueError):
                store.ingest(bad)
            store.ingest(p)
            store.ingest(p)
            self.assertEqual(len(store.relations()), 2)
        finally:
            store.close()

    def test_paragraph_is_not_item_and_parent_is_not_item(self):
        result = extract("该行为违反《保险法》第一百三十一条第四款。", self.regs)
        self.assertEqual(result["records"][0]["match_status"], "unmatched")
        parent = [{"law_name": "中华人民共和国保险法", "article_no": "131", "article_text": "整条内容"}]
        result = extract("该行为违反《保险法》第一百三十一条第四项。", parent)
        self.assertEqual(result["records"][0]["match_status"], "unmatched")

    def test_unknown_or_conflicting_basis_requires_review(self):
        for text in ["见《保险法》第八十六条。", "该行为违反《保险法》第八十六条，依据规定决定处罚。"]:
            self.assertEqual(extract(text, self.regs)["records"][0]["match_status"], "review_role")
