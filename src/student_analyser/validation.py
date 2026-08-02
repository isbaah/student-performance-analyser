"""Cross-cutting validation that spans multiple terms (Section 8 of the spec).

Most row-level validation (range checks, blank/partial subjects, duplicate names within a
single term, both-Ga-and-Twi-assessed) is generated directly by `parser.parse_workbook`,
which has the row context readily available. This module covers the checks that only make
sense once two or more terms have been uploaded and matched.
"""

from __future__ import annotations

from student_analyser.matching import MatchResult
from student_analyser.models import ParsedTerm, ValidationIssue

MIN_STUDENTS_FOR_ATTENDANCE_CHECK = 3


def build_term_summary_cards(parsed_terms: list[ParsedTerm]) -> list[dict]:
    """One summary card per uploaded term, for the Data Quality tab (Section 16)."""
    cards = []
    for pt in parsed_terms:
        cards.append(
            {
                "term": pt.term,
                "filename": pt.filename,
                "status": "Accepted" if pt.accepted else "Rejected",
                "students_found": pt.students_found,
                "subjects_found": pt.subjects_found,
                "valid_assessment_records": pt.valid_assessment_records,
                "errors": len(pt.errors),
                "warnings": len(pt.warnings),
                "detection_method": pt.detection_method,
            }
        )
    return cards


def _attendance_by_student(pt: ParsedTerm, match_result: MatchResult) -> dict[str, float]:
    values: dict[str, float] = {}
    for record in pt.records:
        if record.attendance is None:
            continue
        key = match_result.key_by_term_name.get((pt.term, record.student_name_normalized))
        if key is None:
            continue
        values[key] = record.attendance
    return values


def check_identical_attendance_across_terms(
    parsed_terms: list[ParsedTerm], match_result: MatchResult
) -> list[ValidationIssue]:
    """Informational check: attendance figures that are suspiciously identical between terms.

    `Source` has no attendance denominator (see IMPLEMENTATION_PLAN.md 1.5), so this cannot
    tell a teacher the attendance is *wrong* -- only that it looks copy-pasted and is worth a
    second look.
    """
    accepted = [pt for pt in parsed_terms if pt.accepted]
    issues: list[ValidationIssue] = []
    for i, term_a in enumerate(accepted):
        for term_b in accepted[i + 1 :]:
            att_a = _attendance_by_student(term_a, match_result)
            att_b = _attendance_by_student(term_b, match_result)
            common_keys = set(att_a) & set(att_b)
            if len(common_keys) < MIN_STUDENTS_FOR_ATTENDANCE_CHECK:
                continue
            if all(att_a[k] == att_b[k] for k in common_keys):
                issues.append(
                    ValidationIssue(
                        severity="info",
                        category="attendance_comparability",
                        term=f"{term_a.term} / {term_b.term}",
                        message=(
                            f"Every matched student has exactly the same attendance figure in "
                            f"{term_a.term} and {term_b.term} ({len(common_keys)} students compared). "
                            "This is often a copy-forward artefact rather than freshly recorded "
                            "attendance -- worth checking the source workbook."
                        ),
                    )
                )
    return issues


def check_unmatched_names_across_terms(
    parsed_terms: list[ParsedTerm], match_result: MatchResult
) -> list[ValidationIssue]:
    """Informational check: students present in some uploaded terms but not others."""
    accepted = [pt for pt in parsed_terms if pt.accepted]
    if len(accepted) < 2:
        return []

    terms_by_key: dict[str, set[str]] = {}
    for pt in accepted:
        for record in pt.records:
            key = match_result.key_by_term_name.get((pt.term, record.student_name_normalized))
            if key is None:
                continue
            terms_by_key.setdefault(key, set()).add(pt.term)

    uploaded_terms = {pt.term for pt in accepted}
    issues: list[ValidationIssue] = []
    for key, terms_present in terms_by_key.items():
        missing = uploaded_terms - terms_present
        if not missing:
            continue
        display_name = match_result.display_name_by_key.get(key, key)
        issues.append(
            ValidationIssue(
                severity="info",
                category="unmatched_name",
                student_name=display_name,
                message=(
                    f"{display_name} was found in {', '.join(sorted(terms_present))} but not in "
                    f"{', '.join(sorted(missing))}. This may be a new or leaving student, or a "
                    "name spelled differently between terms -- check the fuzzy-match suggestions below."
                ),
            )
        )
    return issues


def collect_cross_term_issues(
    parsed_terms: list[ParsedTerm], match_result: MatchResult
) -> list[ValidationIssue]:
    return [
        *check_identical_attendance_across_terms(parsed_terms, match_result),
        *check_unmatched_names_across_terms(parsed_terms, match_result),
    ]
