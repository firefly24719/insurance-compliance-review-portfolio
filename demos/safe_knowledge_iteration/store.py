from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from pathlib import Path


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def normalize(text):
    return re.sub(r"\W+", "", text).lower()


def lexical_score(query, text):
    left, right = set(normalize(query)), set(normalize(text))
    return len(left & right) / max(1, len(left | right))


class KnowledgeIteration:
    """Trusted in-process actors, NOT a web authentication service."""

    def __init__(self, path: str | Path, seed: list[dict], holdout: list[dict]):
        if not holdout or len({r["query"] for r in holdout}) != len(holdout):
            raise ValueError("a nonempty, distinct holdout is required")
        if any(not r.get("relevant_ids") for r in holdout):
            raise ValueError("holdout labels cannot be empty")
        self.holdout = json.loads(canonical(holdout))
        self.holdout_hash = digest(self.holdout)
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.executescript("""
        PRAGMA foreign_keys=ON;
        CREATE TABLE IF NOT EXISTS actors (name TEXT PRIMARY KEY, role TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS versions (
          id INTEGER PRIMARY KEY, parent INTEGER, snapshot TEXT NOT NULL,
          hash TEXT NOT NULL, released INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS active (singleton INTEGER PRIMARY KEY CHECK(singleton=1), version_id INTEGER);
        CREATE TABLE IF NOT EXISTS feedback (
          id INTEGER PRIMARY KEY, owner TEXT NOT NULL, query TEXT NOT NULL,
          case_id TEXT NOT NULL, scope TEXT NOT NULL, weight REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS candidates (
          id INTEGER PRIMARY KEY, owner TEXT NOT NULL, feedback_query TEXT NOT NULL,
          payload TEXT NOT NULL, state TEXT NOT NULL, reviewer TEXT);
        CREATE TABLE IF NOT EXISTS evaluations (
          version_id INTEGER PRIMARY KEY, snapshot_hash TEXT, holdout_hash TEXT,
          passed INTEGER, result TEXT);
        CREATE TABLE IF NOT EXISTS release_events (
          seq INTEGER PRIMARY KEY, action TEXT, from_version INTEGER,
          to_version INTEGER, operator TEXT, detail TEXT);
        """)
        if not self.con.execute("SELECT 1 FROM versions").fetchone():
            payload = {"cases": seed}
            with self.con:
                self.con.executemany("INSERT INTO actors VALUES(?,?)",
                                     [("user_a", "user"), ("user_b", "user"),
                                      ("reviewer", "reviewer"), ("operator", "operator")])
                self.con.execute("INSERT INTO versions VALUES(1,NULL,?,?,1)",
                                 (canonical(payload), digest(payload)))
                self.con.execute("INSERT INTO active VALUES(1,1)")

    def close(self):
        self.con.close()

    def role(self, actor, required):
        r = self.con.execute("SELECT role FROM actors WHERE name=?", (actor,)).fetchone()
        if not r or r["role"] not in required:
            raise PermissionError("actor_role_not_allowed")

    def active_version(self):
        return self.con.execute("SELECT version_id FROM active WHERE singleton=1").fetchone()[0]

    def snapshot(self, version=None):
        vid = version if version is not None else self.active_version()
        row = self.con.execute("SELECT * FROM versions WHERE id=?", (vid,)).fetchone()
        if not row:
            raise ValueError("unknown_version")
        data = json.loads(row["snapshot"])
        if digest(data) != row["hash"]:
            raise ValueError("snapshot_integrity_failed")
        return data

    def rank(self, query, user=None, personal=True, version=None):
        if user is not None:
            self.role(user, {"user", "reviewer", "operator"})
        snapshot = self.snapshot(version)
        weights = {}
        if personal and user:
            for row in self.con.execute(
                "SELECT case_id,weight,query FROM feedback WHERE owner=? AND scope='personal'", (user,)
            ):
                if normalize(row["query"]) == normalize(query):
                    weights[row["case_id"]] = weights.get(row["case_id"], 0) + row["weight"]
        results = []
        for case in snapshot["cases"]:
            base = lexical_score(query, case["text"]) + float(case.get("bias", 0))
            boost = weights.get(case["id"], 0)
            results.append({"case_id": case["id"], "base_score": round(base, 6),
                            "personal_score": round(boost, 6), "score": round(base + boost, 6)})
        return sorted(results, key=lambda row: (-row["score"], row["case_id"]))

    def add_personal(self, owner, query, case_id, weight=1.0):
        self.role(owner, {"user"})
        if case_id not in {c["id"] for c in self.snapshot()["cases"]}:
            raise ValueError("unknown_active_case")
        if weight not in (-1.0, 1.0) or not query.strip():
            raise ValueError("invalid_feedback")
        with self.con:
            return self.con.execute("INSERT INTO feedback(owner,query,case_id,scope,weight) VALUES(?,?,?,'personal',?)",
                                    (owner, query, case_id, weight)).lastrowid

    def feedback_for(self, requester, owner):
        self.role(requester, {"user"})
        if requester != owner:
            raise PermissionError("cross_account_feedback_read")
        return [dict(r) for r in self.con.execute("SELECT * FROM feedback WHERE owner=?", (owner,))]

    def submit_public(self, owner, feedback_query, case):
        self.role(owner, {"user"})
        if normalize(feedback_query) in {normalize(r["query"]) for r in self.holdout}:
            raise ValueError("holdout_query_cannot_be_feedback")
        if not feedback_query.strip() or not case.get("id", "").startswith("SYN-") or not case.get("text", "").strip():
            raise ValueError("synthetic_case_required")
        if case["id"] in {c["id"] for c in self.snapshot()["cases"]}:
            raise ValueError("duplicate_case_id")
        clean = {"id": case["id"], "text": case["text"], "bias": float(case.get("bias", 0))}
        if not math.isfinite(clean["bias"]) or not -2 <= clean["bias"] <= 2:
            raise ValueError("finite_bounded_candidate_bias_required")
        with self.con:
            return self.con.execute(
                "INSERT INTO candidates(owner,feedback_query,payload,state) VALUES(?,?,?,'pending_review')",
                (owner, feedback_query, canonical(clean))).lastrowid

    def review(self, actor, candidate_id, approve=True):
        self.role(actor, {"reviewer"})
        with self.con:
            r = self.con.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
            if not r or r["state"] != "pending_review":
                raise ValueError("candidate_not_pending")
            if actor == r["owner"]:
                raise PermissionError("self_review_forbidden")
            self.con.execute("UPDATE candidates SET state=?,reviewer=? WHERE id=?",
                             ("approved" if approve else "rejected", actor, candidate_id))

    def build_version(self, actor, candidate_id):
        self.role(actor, {"operator"})
        r = self.con.execute("SELECT * FROM candidates WHERE id=?", (candidate_id,)).fetchone()
        if not r or r["state"] != "approved":
            raise ValueError("candidate_not_approved")
        parent = self.active_version()
        snapshot = self.snapshot(parent)
        case = json.loads(r["payload"])
        if case["id"] in {c["id"] for c in snapshot["cases"]}:
            raise ValueError("duplicate_case_id")
        snapshot["cases"].append(case)
        with self.con:
            vid = self.con.execute("INSERT INTO versions(parent,snapshot,hash) VALUES(?,?,?)",
                                   (parent, canonical(snapshot), digest(snapshot))).lastrowid
            self.con.execute("UPDATE candidates SET state='versioned' WHERE id=?", (candidate_id,))
        return vid

    def evaluate(self, actor, version):
        self.role(actor, {"operator"})
        if digest(self.holdout) != self.holdout_hash:
            raise ValueError("holdout_integrity_failed")
        v = self.con.execute("SELECT * FROM versions WHERE id=?", (version,)).fetchone()
        if not v or v["released"] or v["parent"] != self.active_version():
            raise ValueError("stale_or_released_candidate")
        self.snapshot(version)
        predictions = []
        for r in self.holdout:
            found = self.rank(r["query"], personal=False, version=version)[0]["case_id"]
            baseline = self.rank(r["query"], personal=False, version=v["parent"])[0]["case_id"]
            predictions.append({"query_id": r["id"], "predicted": found,
                                "relevant_ids": r["relevant_ids"],
                                "correct": found in r["relevant_ids"],
                                "baseline_correct": baseline in r["relevant_ids"]})
        good = sum(r["correct"] for r in predictions)
        base_good = sum(r["baseline_correct"] for r in predictions)
        passed = good == len(predictions) and good >= base_good
        result = {"split": "synthetic_holdout_v1", "rows": len(predictions), "correct": good,
                  "baseline_correct": base_good, "passed": passed,
                  "snapshot_hash": v["hash"], "holdout_hash": self.holdout_hash,
                  "predictions": predictions,
                  "scope": "mechanism_only_not_statistical_retrieval_quality"}
        with self.con:
            self.con.execute("INSERT OR REPLACE INTO evaluations VALUES(?,?,?,?,?)",
                             (version, v["hash"], self.holdout_hash, int(passed), canonical(result)))
        return result

    def publish(self, actor, version):
        self.role(actor, {"operator"})
        with self.con:
            current = self.active_version()
            v = self.con.execute("SELECT * FROM versions WHERE id=?", (version,)).fetchone()
            e = self.con.execute("SELECT * FROM evaluations WHERE version_id=?", (version,)).fetchone()
            if not v or v["parent"] != current or v["released"]:
                raise ValueError("stale_or_released_candidate")
            self.snapshot(version)
            if (not e or not e["passed"] or e["snapshot_hash"] != v["hash"]
                    or e["holdout_hash"] != self.holdout_hash or digest(self.holdout) != self.holdout_hash):
                self.con.execute("INSERT INTO release_events(action,from_version,to_version,operator,detail) VALUES('publish_blocked',?,?,?,?)",
                                 (current, version, actor, "missing_or_failed_evaluation"))
                blocked = True
            else:
                self.con.execute("UPDATE active SET version_id=? WHERE singleton=1", (version,))
                self.con.execute("UPDATE versions SET released=1 WHERE id=?", (version,))
                self.con.execute("INSERT INTO release_events(action,from_version,to_version,operator,detail) VALUES('publish',?,?,?,?)",
                                 (current, version, actor, "holdout_guard_passed"))
                blocked = False
        if blocked:
            raise ValueError("release_guard_blocked")

    def rollback(self, actor, target):
        self.role(actor, {"operator"})
        with self.con:
            current = self.active_version()
            ancestors = set()
            cursor = current
            while cursor is not None:
                r = self.con.execute("SELECT parent,released FROM versions WHERE id=?", (cursor,)).fetchone()
                if r and r["released"]:
                    ancestors.add(cursor)
                cursor = r["parent"] if r else None
            if target not in ancestors or target == current:
                raise ValueError("rollback_requires_released_ancestor")
            self.snapshot(target)
            self.con.execute("UPDATE active SET version_id=? WHERE singleton=1", (target,))
            self.con.execute("INSERT INTO release_events(action,from_version,to_version,operator,detail) VALUES('rollback',?,?,?,?)",
                             (current, target, actor, "restored_snapshot_membership_and_scores"))

    def events(self):
        return [dict(r) for r in self.con.execute("SELECT * FROM release_events ORDER BY seq")]
