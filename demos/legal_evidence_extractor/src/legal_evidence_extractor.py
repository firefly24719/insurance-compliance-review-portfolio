from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping


CHINESE_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
CHINESE_UNITS = {"十": 10, "百": 100, "千": 1000}


def chinese_number(value: str) -> int | None:
    """Convert a small Chinese integer such as 十七 or 一百七十 to int."""

    value = value.strip()
    if not value:
        return None
    if value.isdigit():
        return int(value)
    total = 0
    section = 0
    number = 0
    for char in value:
        if char in CHINESE_DIGITS:
            number = CHINESE_DIGITS[char]
        elif char in CHINESE_UNITS:
            unit = CHINESE_UNITS[char]
            if number == 0:
                number = 1
            section += number * unit
            number = 0
        else:
            return None
    return total + section + number


def normalize_law_name(name: str, aliases: Mapping[str, str] | None = None) -> str:
    value = re.sub(r"\s+", "", name or "").strip("《》")
    default_aliases = {
        "保险法": "中华人民共和国保险法",
        "中华人民共和国保险法": "中华人民共和国保险法",
    }
    default_aliases.update(aliases or {})
    return default_aliases.get(value, value)


def normalize_article_no(article: str, qualifier: str | None = None) -> str:
    number = chinese_number(article)
    if number is None:
        return ""
    if qualifier:
        q = qualifier.strip()
        q_num = chinese_number(q)
        if q_num is not None:
            return f"{number}({q_num})"
    return str(number)


@dataclass(frozen=True)
class Reference:
    law_name: str
    article_no: str
    start: int
    end: int
    raw: str


def _reference_pattern() -> re.Pattern[str]:
    law = r"《(?P<law>[^》]+)》"
    article = r"第(?P<article>[0-9一二两三四五六七八九十百千〇零]+)条"
    qualifier = (
        r"(?:(?:第(?P<qualifier>[0-9一二两三四五六七八九十百千〇零]+)(?P<level>款|项))|"
        r"(?:第?[（(](?P<item>[0-9一二两三四五六七八九十百千〇零]+)[）)]项?))?"
    )
    return re.compile(law + article + qualifier)


REFERENCE_RE = _reference_pattern()


def find_references(text: str, aliases: Mapping[str, str] | None = None) -> list[Reference]:
    references: list[Reference] = []
    for match in REFERENCE_RE.finditer(text):
        qualifier = match.group("item") or match.group("qualifier")
        suffix = "" if not match.group("item") else qualifier
        article_no = normalize_article_no(match.group("article"), suffix or None)
        if match.group("qualifier") and not match.group("item"):
            article_no = normalize_article_no(match.group("article"), qualifier)
            if match.group("level") == "款":
                article_no = f"{chinese_number(match.group('article'))}:paragraph:{chinese_number(qualifier)}"
        references.append(
            Reference(
                law_name=normalize_law_name(match.group("law"), aliases),
                article_no=article_no,
                start=match.start(),
                end=match.end(),
                raw=match.group(0),
            )
        )
    return references


def _sentence_bounds(text: str, position: int) -> tuple[int, int]:
    starts = [0]
    for match in re.finditer(r"[。！？；\n]", text):
        starts.append(match.end())
    start = max((candidate for candidate in starts if candidate <= position), default=0)
    end_match = re.search(r"[。！？；\n]", text[position:])
    end = len(text) if end_match is None else position + end_match.end()
    return start, end


def _evidence_for_reference(text: str, reference: Reference) -> dict[str, Any]:
    start, end = _sentence_bounds(text, reference.start)
    evidence = text[start:end]
    stripped = re.sub(r"\s+", "", evidence)
    citation_only = re.fullmatch(r"[依据根据按照依照参照]*《[^》]+》第[^。！？；\n]+条[第（(0-9一二两三四五六七八九十百千〇零））()项款]*[。！？；]", stripped)
    if not evidence.strip() or citation_only:
        return {
            "text": evidence,
            "start": start,
            "end": end,
            "status": "insufficient",
            "reason": "citation_without_operational_context",
        }
    return {"text": evidence, "start": start, "end": end, "status": "located", "reason": "sentence_span"}


def _infer_basis_role(evidence: str) -> str:
    compact = re.sub(r"\s+", "", evidence)
    penalty_markers = ("依据", "根据", "依照", "决定", "罚款", "警告", "处罚")
    substantive_markers = ("违反", "违法行为", "不符合", "存在")
    has_penalty = any(marker in compact for marker in penalty_markers)
    has_substantive = any(marker in compact for marker in substantive_markers)
    if has_penalty and has_substantive:
        return "review_required"
    if has_penalty:
        return "penalty_rule"
    if any(marker in compact for marker in substantive_markers):
        return "substantive_rule"
    return "review_required"


def load_regulations(path: str | Path) -> list[dict[str, Any]]:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _article_candidates(regulations: Iterable[Mapping[str, Any]], law_name: str, article_no: str) -> list[Mapping[str, Any]]:
    candidates = []
    for record in regulations:
        if normalize_law_name(str(record.get("law_name", ""))) != law_name:
            continue
        record_no = str(record.get("article_no", ""))
        # A whole article is NOT evidence for a requested paragraph or item.
        if record_no == article_no:
            candidates.append(record)
    return candidates


def extract(text: str, regulations: Iterable[Mapping[str, Any]], *, aliases: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Extract references and return an auditable result without forced matching."""

    references = find_references(text, aliases)
    records: list[dict[str, Any]] = []
    issues: list[dict[str, Any]] = []
    regulations_list = list(regulations)

    for reference in references:
        evidence = _evidence_for_reference(text, reference)
        candidates = _article_candidates(regulations_list, reference.law_name, reference.article_no)
        if len(candidates) == 1:
            match_status = "matched" if evidence["status"] == "located" else "review_evidence"
            regulation = candidates[0]
        elif len(candidates) > 1:
            match_status = "review_ambiguous"
            regulation = None
        else:
            match_status = "unmatched"
            regulation = None

        record: dict[str, Any] = {
            "law_name": reference.law_name,
            "article_no": reference.article_no,
            "article_text": regulation.get("article_text", "") if regulation else "",
            "basis_role": _infer_basis_role(evidence["text"]),
            "evidence_text": evidence["text"],
            "evidence_start": evidence["start"],
            "evidence_end": evidence["end"],
            "evidence_status": evidence["status"],
            "match_status": match_status,
            "public_source": regulation.get("source", {}) if regulation else {},
            "reference_raw": reference.raw,
            "article_version": regulation.get("version", "") if regulation else "",
        }
        if match_status == "matched" and record["basis_role"] == "review_required":
            match_status = record["match_status"] = "review_role"
        if match_status != "matched":
            reason = {
                "unmatched": "no_unique_public_article_match",
                "review_ambiguous": "multiple_public_article_versions_or_records",
                "review_evidence": evidence["reason"],
                "review_role": "missing_or_conflicting_basis_role",
            }.get(match_status, "manual_review_required")
            record["review_reason"] = reason
            issues.append({"type": match_status, "article_no": reference.article_no, "reason": reason})
        records.append(record)

    if not references:
        issues.append({"type": "no_reference", "reason": "no_explicit_law_article_reference_found"})

    return {
        "records": records,
        "issues": issues,
        "status": "matched" if records and not issues else ("review" if records or issues else "empty"),
        "input_length": len(text),
    }

