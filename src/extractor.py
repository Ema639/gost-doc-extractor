"""
Extract abbreviations and terms+definitions from OCR text of GOST/OST documents.

Strategy
--------
1. Scan lines for a recognised section header (case-insensitive regex).
2. Collect subsequent lines until the next numbered section header is found.
3. Parse the collected text with format-specific heuristics.

GOST documents follow predictable patterns:
  Abbreviations: "АСУ — Автоматизированная система управления"
                 "АСУ - Автоматизированная система управления"
  Terms:         "3.1 термин: Определение."           (same line)
                 "3.1\nтермин\nОпределение..."        (multi-line / tri-block)
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------

@dataclass
class ExtractedAbbreviation:
    abbreviation: str
    definition: str


@dataclass
class ExtractedTerm:
    term: str
    definition: str


@dataclass
class ExtractionResult:
    abbreviations: list[ExtractedAbbreviation] = field(default_factory=list)
    terms: list[ExtractedTerm] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Section header patterns
# ---------------------------------------------------------------------------

_TERM_HEADERS = re.compile(
    r"термин[ыа][\s,]+и[\s,]+определени[яе]"
    r"|термин[ыа],?\s+определени[яе]\s+и\s+сокращени[яе]"
    r"|термин[ыа],?\s*определени[яе]"
    r"|определени[яе]\s+и\s+термин[ыа]"
    r"|перечень\s+терминов"
    r"|основные\s+термин[ыа]",
    re.IGNORECASE,
)

_ABBREV_HEADERS = re.compile(
    r"перечень\s+сокращени[йя]"
    r"|список\s+сокращени[йя]"
    r"|принят[ыые][её]?\s+сокращени[яе]"
    r"|обозначени[яе]\s+и\s+сокращени[яе]"
    r"|сокращени[яе]\s+и\s+обозначени[яе]"
    r"|условные\s+обозначени[яе]"
    r"|\bсокращени[яе]\b",
    re.IGNORECASE,
)

# Pattern for a new top-level numbered section ("4 Обозначения", "5. Общие требования")
_NEW_SECTION = re.compile(r"^\s*\d{1,2}(?:\.\s|\s+)[А-ЯЁ][а-яёА-ЯЁa-zA-Z]{2,}")

# Separators used between abbreviation/term and its definition
_SEPARATOR = re.compile(r"\s*[—–\-]\s*|\s*[:]\s+")

# Abbreviation line: starts with 2-15 uppercase Cyrillic/Latin chars, then separator
_ABBREV_LINE = re.compile(
    r"^(?P<abbr>[А-ЯЁA-Z][А-ЯЁA-Za-z0-9\-\.]{1,14})\s*(?:[—–\-]|:)\s*(?P<defn>.+)$"
)

# Numbered term line: "3.1 term: definition" or "3.1.2 term — definition"
_NUMBERED_TERM = re.compile(
    r"^\d+(?:\.\d+)+\s+(?P<term>[^:—–\-]{3,80}?)\s*(?:[—–\-]|:)\s*(?P<defn>.+)$"
)

# Simple term line (Russian text): "термин — определение"
_SIMPLE_TERM = re.compile(
    r"^(?P<term>[а-яёА-ЯЁ][а-яёА-ЯЁ\s\-]{2,60}?)\s*(?:[—–\-]|:)\s+(?P<defn>[а-яёА-ЯЁ].{5,})$",
    re.IGNORECASE,
)

# Standalone section number (e.g. "3.1") that precedes the term on the next line
_ONLY_NUMBER = re.compile(r"^\d+(?:\.\d+)+\s*$")


# ---------------------------------------------------------------------------
# Extractor
# ---------------------------------------------------------------------------

class DocumentExtractor:
    """Stateless extractor: call `extract(text)` for each document."""

    def extract(self, text: str) -> ExtractionResult:
        result = ExtractionResult()

        abbrev_block = self._find_section(text, _ABBREV_HEADERS)
        if abbrev_block:
            result.abbreviations = self._parse_abbreviations(abbrev_block)

        term_block = self._find_section(text, _TERM_HEADERS)
        if term_block:
            result.terms = self._parse_terms(term_block)

        # Some documents merge both sections under "Термины … и сокращения"
        if term_block and not result.abbreviations:
            result.abbreviations = self._parse_abbreviations(term_block)

        return result

    # ------------------------------------------------------------------
    # Section finding
    # ------------------------------------------------------------------

    def _find_section(self, text: str, header_re: re.Pattern) -> Optional[str]:
        lines = text.splitlines()
        start: Optional[int] = None

        for i, line in enumerate(lines):
            if header_re.search(line):
                start = i
                break

        if start is None:
            return None

        collected: list[str] = []
        for line in lines[start + 1:]:
            # Stop at the next numbered section (must be at least a few lines in)
            if len(collected) > 3 and _NEW_SECTION.match(line):
                break
            collected.append(line)

        return "\n".join(collected).strip() or None

    # ------------------------------------------------------------------
    # Abbreviation parsing
    # ------------------------------------------------------------------

    def _parse_abbreviations(self, block: str) -> list[ExtractedAbbreviation]:
        results: list[ExtractedAbbreviation] = []
        current_abbr: Optional[str] = None
        current_parts: list[str] = []

        for raw_line in block.splitlines():
            line = raw_line.strip()
            if not line:
                self._flush_abbrev(current_abbr, current_parts, results)
                current_abbr, current_parts = None, []
                continue

            m = _ABBREV_LINE.match(line)
            if m:
                self._flush_abbrev(current_abbr, current_parts, results)
                current_abbr = m.group("abbr").strip()
                current_parts = [m.group("defn").strip()]
            elif current_abbr:
                # continuation line for a long definition
                current_parts.append(line)

        self._flush_abbrev(current_abbr, current_parts, results)
        return results

    @staticmethod
    def _flush_abbrev(abbr, parts, results):
        if abbr and parts:
            defn = " ".join(parts).strip()
            if defn:
                results.append(ExtractedAbbreviation(abbreviation=abbr, definition=defn))

    # ------------------------------------------------------------------
    # Term parsing
    # ------------------------------------------------------------------

    def _parse_terms(self, block: str) -> list[ExtractedTerm]:
        """Parse both inline and multi-line GOST term formats."""
        results: list[ExtractedTerm] = []
        lines = block.splitlines()

        current_term: Optional[str] = None
        current_parts: list[str] = []
        pending_number: bool = False  # just saw a standalone "3.1" line

        i = 0
        while i < len(lines):
            line = lines[i].strip()
            i += 1

            if not line:
                self._flush_term(current_term, current_parts, results)
                current_term, current_parts, pending_number = None, [], False
                continue

            # Case 1: numbered inline "3.1 term: definition"
            m = _NUMBERED_TERM.match(line)
            if m:
                self._flush_term(current_term, current_parts, results)
                current_term = m.group("term").strip()
                current_parts = [m.group("defn").strip()]
                pending_number = False
                continue

            # Case 2: standalone section number — term follows on next non-empty line
            if _ONLY_NUMBER.match(line):
                self._flush_term(current_term, current_parts, results)
                current_term, current_parts = None, []
                pending_number = True
                continue

            # Case 3: after a standalone number, this line is the term
            if pending_number:
                current_term = line
                current_parts = []
                pending_number = False
                continue

            # Case 4: "термин — определение" or "термин: определение" (simple)
            m = _SIMPLE_TERM.match(line)
            if m and not current_term:
                self._flush_term(current_term, current_parts, results)
                current_term = m.group("term").strip()
                current_parts = [m.group("defn").strip()]
                continue

            # Otherwise: continuation of current definition
            if current_term is not None:
                current_parts.append(line)

        self._flush_term(current_term, current_parts, results)
        return results

    @staticmethod
    def _flush_term(term, parts, results):
        if term and parts:
            defn = " ".join(p for p in parts if p).strip()
            if len(defn) > 3:
                results.append(ExtractedTerm(term=term, definition=defn))
