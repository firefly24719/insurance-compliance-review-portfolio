"""Runnable mechanism assertions shared by CLI and integration tests."""
from pathlib import Path
import json

from demos.legal_evidence_extractor import extract, load_regulations
from demos.source_traceability_agent.agent import collect, adapt
from demos.source_traceability_agent.knowledge import EvidenceStore
from demos.safe_knowledge_iteration.store import KnowledgeIteration

ROOT = Path(__file__).resolve().parents[1]
LEGAL = ROOT / "demos/legal_evidence_extractor/fixtures"
PARTY = "合成保险机构甲"
DOC_NO = "演示罚决字〔2026〕001号"
# This URL is invented metadata, never fetched and never a real penalty record.
URL = "https://www.nfra.gov.cn/portfolio-fixture/synthetic-decision.html"


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def legal_demo():
    return extract((LEGAL / "synthetic_penalty_multi.txt").read_text(encoding="utf-8"),
                   load_regulations(LEGAL / "regulations.json"))


def source_demo(database=":memory:"):
    html = (ROOT / "fixtures/source_document.html").read_text(encoding="utf-8")
    index = (ROOT / "fixtures/source_list.html").read_text(encoding="utf-8")
    docs = {
        "specific_document": collect(html, URL, PARTY, DOC_NO),
        "unofficial": collect(html, "https://nfra.gov.cn.example.org/doc/1", PARTY, DOC_NO),
        "party_mismatch": collect(html, URL, "合成保险机构乙", DOC_NO),
        "document_mismatch": collect(html, URL, PARTY, "演示罚决字〔2026〕999号"),
        "list_page": collect(index, URL, PARTY, DOC_NO),
    }
    expected = ["PASS", "FAIL", "REVIEW", "REVIEW", "REVIEW"]
    assert [d.status for d in docs.values()] == expected
    case = adapt(docs["specific_document"], load_regulations(LEGAL / "regulations.json"))
    store = EvidenceStore(database)
    try:
        store.ingest(case)
        relations = store.relations()
        assert len(relations) == 2
        assert all(r["span_text"] == docs["specific_document"].text[r["start"]:r["end"]] for r in relations)
    finally:
        store.close()
    return {"verification_mode": "offline_synthetic_fixture", "network_requests": 0,
            "documents": {k: d.to_dict() for k, d in docs.items()},
            "adapted_case": case, "relations": relations}


def iteration_demo(database=":memory:"):
    engine = KnowledgeIteration(database, read_json(ROOT / "fixtures/seed_cases.json"),
                                read_json(ROOT / "fixtures/holdout.json"))
    try:
        if engine.active_version() != 1 or engine.events():
            raise ValueError("demo requires a fresh database")
        query = "投保领取补贴"
        before = engine.rank(query, "user_a")
        b_before = engine.rank(query, "user_b")
        engine.add_personal("user_a", query, "SYN-GIFT")
        a_after = engine.rank(query, "user_a")
        b_after = engine.rank(query, "user_b")
        off = engine.rank(query, "user_a", personal=False)
        assert before[0]["case_id"] != a_after[0]["case_id"]
        assert b_before == b_after == off
        try:
            engine.feedback_for("user_b", "user_a")
            raise AssertionError("cross-account read was accepted")
        except PermissionError:
            isolation_denied = True
        candidate = engine.submit_public("user_a", "演示新增合同外补贴材料",
                   {"id": "SYN-NEW-GIFT", "text": "投保领取合同以外补贴加油券"})
        assert not any(r["case_id"] == "SYN-NEW-GIFT" for r in engine.rank(query))
        try:
            engine.build_version("operator", candidate)
            raise AssertionError("unapproved candidate was accepted")
        except ValueError:
            pending_blocked = True
        bad = engine.submit_public("user_b", "演示无关候选数据",
                                 {"id": "SYN-BAD", "text": "无关合成条目", "bias": 2.0})
        engine.review("reviewer", bad)
        bad_version = engine.build_version("operator", bad)
        bad_eval = engine.evaluate("operator", bad_version)
        assert not bad_eval["passed"]
        try:
            engine.publish("operator", bad_version)
            raise AssertionError("failed candidate was published")
        except ValueError:
            release_blocked = True
        assert engine.active_version() == 1
        engine.review("reviewer", candidate)
        good_version = engine.build_version("operator", candidate)
        good_eval = engine.evaluate("operator", good_version)
        assert good_eval["passed"]
        public_before = engine.rank("投保领取合同以外补贴加油券", personal=False)
        engine.publish("operator", good_version)
        published = engine.rank("投保领取合同以外补贴加油券", personal=False)
        assert published[0]["case_id"] == "SYN-NEW-GIFT"
        engine.rollback("operator", 1)
        rolled_back = engine.rank("投保领取合同以外补贴加油券", personal=False)
        assert rolled_back == public_before
        assert not any(r["case_id"] == "SYN-NEW-GIFT" for r in rolled_back)
        return {"synthetic": True, "personal_query": query,
                "a_before": before, "a_after": a_after, "a_personal_disabled": off,
                "b_before": b_before, "b_after": b_after,
                "cross_account_read_denied": isolation_denied,
                "unapproved_build_blocked": pending_blocked,
                "failed_release_blocked": release_blocked,
                "failed_evaluation": bad_eval, "passed_evaluation": good_eval,
                "public_before": public_before, "public_after_publish": published,
                "public_after_rollback": rolled_back,
                "rollback_results_identical": rolled_back == public_before,
                "active_version": engine.active_version(), "events": engine.events(),
                "limit": "public synthetic holdout, mechanism demonstration only"}
    finally:
        engine.close()
