"""Post-checks for AI answers: do the numbers and source references in an answer exist in the supplied data?

The checks are deliberately conservative heuristics. They do not prove an answer correct; they flag
figures and citations the model could not have taken from the context, so the UI can warn about them.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

# ISO dates and times are periods, not measured values.
_DATE = re.compile(r"\b\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?)?\b|\b\d{1,2}\.\d{1,2}\.\d{2,4}\b")
_SOURCE_REF = re.compile(r"\[S(\d{1,3})\]")
_URL = re.compile(r"https?://\S+|/[\w\-./]+")
# 1.234.567 or 1 234 (thousands groups), optional decimals; or a plain number with optional decimals.
_NUMBER = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:[.   ]\d{3})+(?:,\d+)?|\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:[.,]\d+)?)(?![\w])")
# Small integers are list numbering, step counts, months or weekdays far more often than metrics.
SMALL_INT_LIMIT = 12


def _variants(token: str) -> list[tuple[float, int]]:
    """Possible readings of a number token as (value, decimals). German and English notation both occur."""
    raw = token.replace(" ", " ").replace(" ", " ")
    out: list[tuple[float, int]] = []
    if " " in raw:
        raw = raw.replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:\.\d{3})+(?:,\d+)?", raw):
        whole, _, dec = raw.partition(",")
        out.append((float(whole.replace(".", "") + (f".{dec}" if dec else "")), len(dec)))
        if raw.count(".") == 1 and "," not in raw:
            out.append((float(raw), 3))  # "1.234" may also be an English decimal
    elif re.fullmatch(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?", raw):
        whole, _, dec = raw.partition(".")
        out.append((float(whole.replace(",", "") + (f".{dec}" if dec else "")), len(dec)))
        if raw.count(",") == 1 and "." not in raw:
            out.append((float(raw.replace(",", ".")), 3))  # "1,234" may also be a German decimal
    else:
        normal = raw.replace(",", ".")
        dec = normal.partition(".")[2]
        out.append((float(normal), len(dec)))
    return out


def extract_numbers(text: str) -> list[str]:
    """Number tokens in prose, without dates, URLs and source markers."""
    cleaned = _SOURCE_REF.sub(" ", _URL.sub(" ", _DATE.sub(" ", text)))
    return [m.group(0) for m in _NUMBER.finditer(cleaned)]


def _context_values(data: Any) -> list[float]:
    values: list[float] = []

    def walk(item: Any) -> None:
        if isinstance(item, bool) or item is None:
            return
        if isinstance(item, (int, float)):
            values.append(float(item))
        elif isinstance(item, str):
            for token in extract_numbers(item):
                values.extend(v for v, _ in _variants(token))
        elif isinstance(item, dict):
            for value in item.values():
                walk(value)
        elif isinstance(item, (list, tuple)):
            for value in item:
                walk(value)

    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            pass
    walk(data)
    return values


def _supported(value: float, decimals: int, context: Iterable[float], percent: bool) -> bool:
    tolerance_abs = 0.5 * 10 ** (-decimals)
    for known in context:
        candidates = [known]
        if percent or abs(known) <= 1:
            candidates.append(known * 100)  # 0.34 in the data → "34 %" in prose
        for candidate in candidates:
            if abs(value - candidate) <= max(tolerance_abs, abs(candidate) * 0.01):
                return True
    return False


def unverified_numbers(answer: str, data: Any) -> list[str]:
    """Numbers in the answer that match no value in the data (rounding and percent notation tolerated)."""
    context = _context_values(data)
    cleaned = _SOURCE_REF.sub(" ", _URL.sub(" ", _DATE.sub(" ", answer)))
    missing: list[str] = []
    for match in _NUMBER.finditer(cleaned):
        token = match.group(0)
        readings = _variants(token)
        if all(v.is_integer() and abs(v) <= SMALL_INT_LIMIT for v, _ in readings):
            continue
        percent = cleaned[match.end():match.end() + 3].lstrip().startswith(("%", "Prozent"))
        if not any(_supported(v, d, context, percent) for v, d in readings) and token not in missing:
            missing.append(token)
    return missing


def cited_sources(answer: str, known_ids: Iterable[str]) -> dict[str, list[str]]:
    """Source markers like [S2] used in the answer, split into known and unknown ids."""
    known = set(known_ids)
    used = list(dict.fromkeys(f"S{n}" for n in _SOURCE_REF.findall(answer)))
    return {"cited": [s for s in used if s in known], "unknown": [s for s in used if s not in known]}


def grounding_report(answer: str, data: Any, source_ids: Iterable[str] = ()) -> dict:
    numbers = extract_numbers(answer)
    report = {"checked_numbers": len(numbers), "unverified_numbers": unverified_numbers(answer, data)}
    ids = list(source_ids)
    if ids:
        report.update(cited_sources(answer, ids))
    return report
