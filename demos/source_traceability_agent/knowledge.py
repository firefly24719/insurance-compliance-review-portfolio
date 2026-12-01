"""Independent relational store; accepts only fully matched synthetic fixture cases."""
import hashlib
import json
import sqlite3
from pathlib import Path


class EvidenceStore:
    def __init__(self, path: str | Path):
        self.con = sqlite3.connect(path)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys=ON")
        self.con.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
          source_id TEXT PRIMARY KEY, url TEXT, body_hash TEXT, mode TEXT);
        CREATE TABLE IF NOT EXISTS cases (
          case_id TEXT PRIMARY KEY, party TEXT, doc_no TEXT, body TEXT,
          source_id TEXT REFERENCES sources(source_id));
        CREATE TABLE IF NOT EXISTS laws (
          law_id TEXT PRIMARY KEY, name TEXT, version TEXT);
        CREATE TABLE IF NOT EXISTS articles (
          article_id TEXT PRIMARY KEY, law_id TEXT REFERENCES laws(law_id),
          reference TEXT, content TEXT, official_url TEXT);
        CREATE TABLE IF NOT EXISTS evidence (
          case_id TEXT REFERENCES cases(case_id), article_id TEXT REFERENCES articles(article_id),
          basis_role TEXT, span_text TEXT, start INTEGER, end INTEGER,
          PRIMARY KEY(case_id,article_id,basis_role,start));
        """)

    def close(self):
        self.con.close()

    def ingest(self, payload: dict):
        if payload.get("case_status") != "accepted_fixture":
            raise ValueError("unaccepted_source_or_evidence")
        doc = payload["source"]
        if doc["network_verified"] or doc["verification_mode"] != "offline_synthetic_fixture":
            raise ValueError("this_demo_only_accepts_fixture_sources")
        if hashlib.sha256(doc["text"].encode("utf-8")).hexdigest() != doc["content_sha256"]:
            raise ValueError("body_hash_mismatch")
        rows = payload["legal_evidence"]["records"]
        for row in rows:
            if row["match_status"] != "matched" or doc["text"][row["evidence_start"]:row["evidence_end"]] != row["evidence_text"]:
                raise ValueError("non_contiguous_or_unmatched_evidence")
        cid = payload["case"]["case_id"]
        sid = doc["content_sha256"]
        previous = self.con.execute("SELECT source_id FROM cases WHERE case_id=?", (cid,)).fetchone()
        if previous and previous["source_id"] != sid:
            raise ValueError("case_id_already_has_different_source")
        with self.con:
            self.con.execute("INSERT OR IGNORE INTO sources VALUES(?,?,?,?)",
                             (sid, doc["source_url"], sid, doc["verification_mode"]))
            self.con.execute("INSERT OR IGNORE INTO cases VALUES(?,?,?,?,?)",
                             (cid, doc["party"], doc["document_no"], doc["text"], sid))
            for r in rows:
                lid = r["law_name"] + "|" + r["article_version"]
                aid = lid + "|" + r["article_no"]
                self.con.execute("INSERT OR IGNORE INTO laws VALUES(?,?,?)",
                                 (lid, r["law_name"], r["article_version"]))
                self.con.execute("INSERT OR IGNORE INTO articles VALUES(?,?,?,?,?)",
                                 (aid, lid, r["article_no"], r["article_text"], r["public_source"]["url"]))
                self.con.execute("INSERT OR IGNORE INTO evidence VALUES(?,?,?,?,?,?)",
                                 (cid, aid, r["basis_role"], r["evidence_text"], r["evidence_start"], r["evidence_end"]))

    def relations(self):
        return [dict(r) for r in self.con.execute("""
        SELECT c.case_id,c.party,l.name AS law_name,a.reference AS article_no,
               a.content AS article_text,e.basis_role,e.span_text,e.start,e.end,
               s.url AS fixture_source_url,s.mode,a.official_url AS law_public_url
          FROM cases c JOIN sources s USING(source_id)
          JOIN evidence e USING(case_id) JOIN articles a USING(article_id)
          JOIN laws l USING(law_id) ORDER BY a.reference
        """)]
