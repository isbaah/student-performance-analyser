"""Name normalisation and cross-term student matching (Section 9 of the spec).

Matching never silently merges uncertain names. Exact normalised-name matches are merged
automatically (they are the same string); anything else is left as a separate student and,
where similar enough, surfaced as a conservative RapidFuzz suggestion for a human to confirm.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

_QUOTE_CHARS = "‘’ʼ′`"
_HYPHEN_CHARS = "‐‑‒–—−"

# Below this score a pair is not worth surfacing at all; above FUZZY_AUTO_CONFIRM_MIN a
# suggestion is shown but never auto-applied, no matter how high the score.
FUZZY_SUGGEST_MIN_SCORE = 82.0


def normalize_name(raw: str | None) -> str:
    """Uppercase, trim, collapse whitespace, standardise hyphens/apostrophes.

    Preserves token order. Removes punctuation other than hyphens and apostrophes, which are
    structurally meaningful in names (e.g. "ABDUL-RAZAK", "O'BRIEN").
    """
    if raw is None:
        return ""
    text = unicodedata.normalize("NFKC", str(raw))
    for ch in _QUOTE_CHARS:
        text = text.replace(ch, "'")
    for ch in _HYPHEN_CHARS:
        text = text.replace(ch, "-")
    text = text.upper().strip()
    text = re.sub(r"[^A-Z0-9'\- ]", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


@dataclass(frozen=True, slots=True)
class FuzzySuggestion:
    name_a: str
    name_b: str
    normalized_a: str
    normalized_b: str
    similarity: float


@dataclass(slots=True)
class MatchResult:
    """Maps each (term, normalized_name) to a stable internal student key.

    Only exact normalised-name equality drives automatic grouping. `suggestions` lists
    conservative fuzzy candidates across the *unmatched remainder* for a teacher to review;
    none of them are applied automatically.
    """

    key_by_term_name: dict[tuple[str, str], str]
    display_name_by_key: dict[str, str]
    suggestions: list[FuzzySuggestion]


def build_student_keys(
    term_student_names: dict[str, list[str]],
) -> MatchResult:
    """Build stable internal keys for students across terms.

    Parameters
    ----------
    term_student_names:
        Mapping of term label -> list of *original displayed* student names appearing in
        that term (one entry per row, duplicates within a term are expected to already have
        been flagged elsewhere and are still matched independently here).
    """
    key_by_term_name: dict[tuple[str, str], str] = {}
    display_name_by_key: dict[str, str] = {}
    normalized_to_key: dict[str, str] = {}
    next_index = 1

    for term, names in term_student_names.items():
        for original_name in names:
            normalized = normalize_name(original_name)
            if normalized in normalized_to_key:
                student_key = normalized_to_key[normalized]
            else:
                student_key = f"S{next_index:04d}"
                next_index += 1
                normalized_to_key[normalized] = student_key
                display_name_by_key[student_key] = original_name
            key_by_term_name[(term, normalized)] = student_key

    suggestions = _conservative_fuzzy_suggestions(list(normalized_to_key.keys()))
    return MatchResult(
        key_by_term_name=key_by_term_name,
        display_name_by_key=display_name_by_key,
        suggestions=suggestions,
    )


def _conservative_fuzzy_suggestions(normalized_names: list[str]) -> list[FuzzySuggestion]:
    """Compare every pair of *distinct* normalised names, surfacing high-similarity pairs.

    This never merges anything -- it only returns candidates for the Data Quality tab so a
    teacher can decide. Comparing all pairs is fine here: class rosters are small (tens of
    students), not thousands.
    """
    suggestions: list[FuzzySuggestion] = []
    unique_names = sorted(set(normalized_names))
    for i, name_a in enumerate(unique_names):
        for name_b in unique_names[i + 1 :]:
            score = fuzz.WRatio(name_a, name_b)
            if score >= FUZZY_SUGGEST_MIN_SCORE:
                suggestions.append(
                    FuzzySuggestion(
                        name_a=name_a,
                        name_b=name_b,
                        normalized_a=name_a,
                        normalized_b=name_b,
                        similarity=round(score, 1),
                    )
                )
    suggestions.sort(key=lambda s: s.similarity, reverse=True)
    return suggestions
