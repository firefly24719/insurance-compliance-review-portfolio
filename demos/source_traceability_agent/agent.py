from __future__ import annotations

import hashlib
import re
from dataclasses import asdict, dataclass
from html.parser import HTMLParser
from urllib.parse import urlsplit

from demos.legal_evidence_extractor import extract


class ArticleParser(HTMLParser):
    """Only consume article text, excluding navigation/script/style."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.depth = 0
        self.ignore = 0
        self.chunks = []
        self.article_count = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "nav"}:
            self.ignore += 1
        if tag == "article":
            self.depth += 1
            self.article_count += 1
        if self.depth and not self.ignore and tag in {"p", "h1", "h2", "br", "div"}:
            self.chunks.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "nav"}:
            self.ignore = max(0, self.ignore - 1)
        if tag == "article":
            self.depth = max(0, self.depth - 1)
        if self.depth and not self.ignore and tag in {"p", "h1", "h2", "div"}:
            self.chunks.append("\n")

    def handle_data(self, data):
        if self.depth and not self.ignore:
            self.chunks.append(data)

    def text(self):
        lines = [re.sub(r"[ \t\r]+", " ", s).strip() for s in "".join(self.chunks).split("\n")]
        return "\n".join(s for s in lines if s)


@dataclass
class URLDoc:
    source_url: str
    title: str
    text: str
    party: str
    document_no: str
    content_sha256: str
    status: str
    reasons: list[str]
    official_domain: bool
    party_match: bool
    document_match: bool
    verification_mode: str = "offline_synthetic_fixture"
    network_verified: bool = False

    def to_dict(self):
        return asdict(self)


def is_official(url: str) -> bool:
    try:
        p = urlsplit(url)
        host = (p.hostname or "").lower()
        return (p.scheme == "https" and p.username is None and p.password is None
                and p.port in (None, 443)
                and (host == "nfra.gov.cn" or host.endswith(".nfra.gov.cn")))
    except ValueError:
        return False


def collect(html: str, url: str, party: str, document_no: str) -> URLDoc:
    """No network I/O: a plausible URL is only metadata for the fixture."""
    parser = ArticleParser()
    parser.feed(html)
    text = parser.text()
    official = is_official(url)
    party_ok = bool(party.strip()) and party in text
    doc_ok = bool(document_no.strip()) and document_no in text
    title = text.split("\n")[0] if text else ""
    reasons = []
    if not official:
        reasons.append("unofficial_or_invalid_source_url")
    if not text:
        reasons.append("missing_article_body")
    try:
        p = urlsplit(url)
    except ValueError:
        p = urlsplit("")
    concrete = (bool(p.path.strip("/")) and parser.article_count == 1
                and ("处罚决定" in title) and not any(x in title for x in ("列表", "汇总", "目录")))
    if not concrete:
        reasons.append("not_a_specific_document")
    if not party_ok:
        reasons.append("party_mismatch_or_missing")
    if not doc_ok:
        reasons.append("document_number_mismatch_or_missing")
    status = "FAIL" if not official or not text else ("REVIEW" if reasons else "PASS")
    return URLDoc(url, title, text, party, document_no,
                  hashlib.sha256(text.encode("utf-8")).hexdigest(),
                  status, reasons, official, party_ok, doc_ok)


def adapt(doc: URLDoc, regulations: list[dict]) -> dict:
    if doc.status != "PASS":
        return {"case_status": "blocked", "source": doc.to_dict(), "legal_evidence": None}
    result = extract(doc.text, regulations)
    return {
        "case_status": "accepted_fixture" if result["status"] == "matched" else "review",
        "case": {"case_id": "SYNTHETIC-DOC-1", "party": doc.party, "document_no": doc.document_no},
        "source": doc.to_dict(), "legal_evidence": result,
    }
