"""Deterministic split of free-text eligibility criteria into numbered lines.

No LLM here: the model later receives these numbered lines, and its
``source_text`` quotes are checked against the same cleaned text.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from pydantic import BaseModel

Section = Literal["inclusion", "exclusion", "unsectioned"]

_HEADER = re.compile(
    r"^(?:\*\*|__)?\s*(?:the\s+)?(?:(?:key|main|major|general)\s+)?(?P<kind>inclusion|exclusion)(?:\s+criteria)?\b(?P<rest>.*)$",
    re.IGNORECASE,
)
# "Medical exclusion criteria", "Study Participant Inclusion Criteria": up to three words first, then "criteria"
_LED_HEADER = re.compile(
    r"^(?:\*\*|__)?\s*(?:[\w-]+\s+){1,3}?(?P<kind>inclusion|exclusion)\s+criteria\b(?P<rest>.*)$", re.IGNORECASE
)
_MARKER = re.compile(r"^(\s*)(?:[*\-•]|\d+[.)])\s+")
_BARE_REST = re.compile(r"[*_:.\s]*")                   # "Inclusion Criteria:", "**Exclusion**", "CRITERIA."
_INLINE_REST = re.compile(r"\s*:\s*(?P<inline>.*\S)")  # "Inclusion: Age 18 or over"
_QUALIFIED_REST = re.compile(                            # "(THERABREAST D1)", "at the time of registration:"
    r"\s*\([^)]*\)[*_:\s]*|\s+(?:at|for|in|during)\b[^:]{0,80}:[*_\s]*", re.IGNORECASE
)
_COHORT = re.compile(r"\s*\((?P<paren>[^)]*\S[^)]*)\)|\s+for\s+(?P<for>[^:]*\S)\s*:", re.IGNORECASE)  # not "at the time of"


def _cohort(rest: str) -> str | None:
    """The cohort a qualified header names: "(THERABREAST D1)" or "for Part B:"; None for time qualifiers."""
    m = _COHORT.match(rest)
    return (m.group("paren") or m.group("for")).strip(" *_") if m else None


def _header(line: str) -> tuple[Section, str | None, str | None] | None:
    """If ``line`` (not a bullet) is a section header: its section, any text to keep as a line, and its cohort."""
    match = _HEADER.match(line) or _LED_HEADER.match(line)
    if not match:
        return None
    kind: Section = match.group("kind").lower()  # type: ignore[assignment]
    rest = match.group("rest")
    if _BARE_REST.fullmatch(rest):
        return kind, None, None
    if _QUALIFIED_REST.fullmatch(rest):
        return kind, line, _cohort(rest)  # keep the qualifier as context, e.g. "Inclusion Criteria for Part B:"
    inline = _INLINE_REST.fullmatch(rest)
    if inline:
        return kind, inline.group("inline"), None
    return None  # prose that merely starts with the word, e.g. "Exclusion of patients with ..."


class CriterionLine(BaseModel):
    section: Section
    index: int
    text: str
    parent: int | None = None  # index of the enclosing bullet, for nested sub-criteria
    cohort: str | None = None  # set by the latest qualified header, e.g. "THERABREAST D1"; reset by a plain one


def clean_text(s: str) -> str:
    """Unicode NFKC (non-breaking spaces -> spaces, micro sign -> mu), collapsed spaces, no trailing whitespace.

    Comparators such as ≥ and ≤ are unaffected by NFKC. Newlines are kept.
    """
    return "\n".join(re.sub(r"[ \t]+", " ", line).strip() for line in _unify(s).split("\n"))


def _unify(s: str) -> str:
    """NFKC, and every line ending as a plain newline."""
    return unicodedata.normalize("NFKC", s).replace("\r\n", "\n").replace("\r", "\n")


def squash(s: str) -> str:
    """clean_text on one line: for comparing a model's quote with the record's text."""
    return re.sub(r"\s+", " ", clean_text(s)).strip()


def split_criteria(text: str | None) -> list[CriterionLine]:
    if not text or not text.strip():
        return []

    section: Section = "unsectioned"
    cohort: str | None = None
    lines: list[CriterionLine] = []
    # Stack of (indent, index) for bullets, to find each nested bullet's parent.
    stack: list[tuple[int, int]] = []

    for raw in _unify(text).split("\n"):
        if not raw.strip():
            continue
        marker = _MARKER.match(raw)
        header = None if marker else _header(clean_text(raw))
        if header:
            section, keep, cohort = header
            stack.clear()
            if keep:
                lines.append(CriterionLine(section=section, index=len(lines), text=keep, cohort=cohort))  # already cleaned
            continue

        indent = len(marker.group(1).expandtabs(4)) if marker else 0
        body = raw[marker.end():] if marker else raw
        body = clean_text(body)

        parent = None
        if marker:
            while stack and stack[-1][0] >= indent:
                stack.pop()
            parent = stack[-1][1] if stack else None
            stack.append((indent, len(lines)))
        else:
            stack.clear()  # prose line ends any bullet nesting

        lines.append(CriterionLine(section=section, index=len(lines), text=body, parent=parent, cohort=cohort))
    return lines
