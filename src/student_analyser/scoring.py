"""Score recalculation and grading (Section 7 of the spec).

Never trust a workbook's own Total/Position. Every score here is recomputed from the raw
Test 1 / Test 2 / Group Work / Project Work / Exam marks.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from student_analyser.config import DEFAULT_GRADE, GRADE_THRESHOLDS
from student_analyser.models import AssessmentStatus


def excel_round(value: float, ndigits: int = 0) -> float:
    """Round the way Excel's ROUND() does: half-away-from-zero, not banker's rounding.

    Python's builtin round() uses round-half-to-even (round(2.5) == 2), but the sample
    workbooks' own formula is `=ROUND(...,0)`, which is half-away-from-zero
    (ROUND(2.5,0) == 3). Tests pin exact grade-boundary and `.5` values against this rule.
    """
    multiplier = 10**ndigits
    scaled = value * multiplier
    if scaled >= 0:
        result = math.floor(scaled + 0.5)
    else:
        result = math.ceil(scaled - 0.5)
    return result / multiplier


class RawMarks(NamedTuple):
    test_1: float | None
    test_2: float | None
    group_work: float | None
    project_work: float | None
    exam_score: float | None


def classify_completeness(marks: RawMarks) -> AssessmentStatus:
    """Classify a subject block as fully assessed, incomplete, or not assessed.

    All five blank -> not_assessed. Some (but not all) blank -> incomplete. All five
    present -> assessed.
    """
    values = (marks.test_1, marks.test_2, marks.group_work, marks.project_work, marks.exam_score)
    blank_count = sum(1 for v in values if v is None)
    if blank_count == len(values):
        return "not_assessed"
    if blank_count > 0:
        return "incomplete"
    return "assessed"


def compute_ca_score(test_1: float, test_2: float, group_work: float, project_work: float) -> float:
    """ca_score = round((test_1 * 0.30 + test_2 + group_work + project_work) / 2, 0)"""
    return excel_round((test_1 * 0.30 + test_2 + group_work + project_work) / 2, 0)


def compute_exam_component(exam_score: float) -> float:
    return exam_score / 2


def compute_final_score(ca_score: float, exam_component: float) -> float:
    return ca_score + exam_component


def grade_for_score(final_score: float) -> tuple[str, str]:
    """Return (grade, grade_description) for a final score using Section 7's thresholds."""
    for threshold, grade, description in GRADE_THRESHOLDS:
        if final_score >= threshold:
            return grade, description
    return DEFAULT_GRADE


class ScoredSubject(NamedTuple):
    assessment_status: AssessmentStatus
    ca_score: float | None
    exam_component: float | None
    final_score: float | None
    grade: str | None
    grade_description: str | None


def score_subject(marks: RawMarks) -> ScoredSubject:
    """Full scoring pipeline for one subject block.

    - not_assessed: every calculated field stays None (excluded from all averages).
    - incomplete: final_score/grade stay None by default (spec: never silently zero-fill);
      the caller is responsible for raising a "partial subject assessment" warning.
    - assessed: full calculation.
    """
    status = classify_completeness(marks)
    if status != "assessed":
        return ScoredSubject(status, None, None, None, None, None)

    ca = compute_ca_score(marks.test_1, marks.test_2, marks.group_work, marks.project_work)
    exam_component = compute_exam_component(marks.exam_score)
    final = compute_final_score(ca, exam_component)
    grade, description = grade_for_score(final)
    return ScoredSubject(status, ca, exam_component, final, grade, description)
