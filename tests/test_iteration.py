import json
import tempfile
import unittest
from pathlib import Path
from demos.scenarios import ROOT, iteration_demo, read_json
from demos.safe_knowledge_iteration.store import KnowledgeIteration


class SafeIterationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "fresh.sqlite3"
        self.seed = read_json(ROOT / "fixtures/seed_cases.json")
        self.holdout = read_json(ROOT / "fixtures/holdout.json")
        self.engine = KnowledgeIteration(self.path, self.seed, self.holdout)

    def tearDown(self):
        self.engine.close()
        self.tmp.cleanup()

    def good_version(self):
        c = self.engine.submit_public("user_a", "新增合成补贴线索",
                                     {"id": "SYN-NEW-GIFT", "text": "投保领取合同以外补贴加油券"})
        self.engine.review("reviewer", c)
        return self.engine.build_version("operator", c)

    def test_entire_release_and_rollback_scenario(self):
        r = iteration_demo()
        self.assertTrue(r["rollback_results_identical"])
        self.assertEqual([e["action"] for e in r["events"]], ["publish_blocked", "publish", "rollback"])

    def test_personal_isolation_and_disable_switch(self):
        e = self.engine
        before = e.rank("投保领取补贴", "user_b")
        e.add_personal("user_a", "投保领取补贴", "SYN-GIFT")
        self.assertEqual(before, e.rank("投保领取补贴", "user_b"))
        self.assertEqual(before, e.rank("投保领取补贴", "user_a", personal=False))
        self.assertNotEqual(before[0]["case_id"], e.rank("投保领取补贴", "user_a")[0]["case_id"])
        with self.assertRaises(PermissionError):
            e.feedback_for("user_b", "user_a")

    def test_pending_and_roles(self):
        e = self.engine
        c = e.submit_public("user_a", "新的示例", {"id": "SYN-X", "text": "候选"})
        self.assertNotIn("SYN-X", [x["case_id"] for x in e.rank("候选")])
        with self.assertRaises(ValueError):
            e.build_version("operator", c)
        with self.assertRaises(PermissionError):
            e.review("user_a", c)
        with self.assertRaises(PermissionError):
            e.publish("user_b", 1)

    def test_publish_requires_server_evaluation(self):
        v = self.good_version()
        with self.assertRaisesRegex(ValueError, "release_guard"):
            self.engine.publish("operator", v)
        self.assertEqual(self.engine.active_version(), 1)

    def test_holdout_not_feedback_or_empty(self):
        with self.assertRaisesRegex(ValueError, "holdout_query"):
            self.engine.submit_public("user_a", self.holdout[0]["query"], {"id": "SYN-X", "text": "示例"})
        with self.assertRaises(ValueError):
            KnowledgeIteration(":memory:", self.seed, [])

    def test_tampered_snapshot_cannot_publish(self):
        v = self.good_version()
        self.engine.evaluate("operator", v)
        with self.engine.con:
            self.engine.con.execute("UPDATE versions SET snapshot=? WHERE id=?", ('{"cases":[]}', v))
        with self.assertRaisesRegex(ValueError, "integrity"):
            self.engine.publish("operator", v)

    def test_changed_holdout_invalidates_evaluation(self):
        v = self.good_version()
        self.engine.evaluate("operator", v)
        self.engine.close()
        new_holdout = self.holdout + [{"id": "H4", "query": "新合成测试", "relevant_ids": ["SYN-REPORT"]}]
        self.engine = KnowledgeIteration(self.path, self.seed, new_holdout)
        with self.assertRaisesRegex(ValueError, "release_guard"):
            self.engine.publish("operator", v)

    def test_reopen_restores_active_queries_and_feedback(self):
        e = self.engine
        e.add_personal("user_a", "投保领取补贴", "SYN-GIFT")
        v = self.good_version()
        e.evaluate("operator", v)
        e.publish("operator", v)
        expected = e.rank("投保领取补贴", "user_a")
        e.close()
        self.engine = KnowledgeIteration(self.path, self.seed, self.holdout)
        self.assertEqual(expected, self.engine.rank("投保领取补贴", "user_a"))
        self.engine.rollback("operator", 1)
        self.assertNotIn("SYN-NEW-GIFT", [x["case_id"] for x in self.engine.rank("投保领取补贴")])

    def test_invalid_rollback_and_feedback(self):
        with self.assertRaises(ValueError):
            self.engine.rollback("operator", 999)
        with self.assertRaises(ValueError):
            self.engine.add_personal("user_a", "合成输入", "SYN-MISSING")
