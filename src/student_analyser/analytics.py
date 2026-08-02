"""Summaries, status/trend classification, and scatter-ready metrics (Sections 11-15).

Everything here operates on plain pandas DataFrames built from already-parsed, already-scored
`AssessmentRecord`s, so it has no knowledge of Excel/openpyxl and is easy to unit test.
"""

from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from student_analyser.config import (
    IMPROVING_DELTA,
    DECLINING_DELTA,
    MONITOR_AVERAGE_RANGE,
    MONITOR_SUBJECT_COUNT_RANGE,
    PASS_MARK,
    STRONG_AVERAGE_THRESHOLD,
    TERM_LABELS,
    URGENT_SUPPORT_SUBJECT_COUNT,
)
from student_analyser.matching import MatchResult
from student_analyser.models import ParsedTerm

ASSESSMENT_COLUMNS = [
    "academic_year",
    "class_name",
    "term",
    "student_id_internal",
    "student_key",
    "student_name",
    "matched_display_name",
    "student_name_normalized",
    "subject",
    "subject_group",
    "assessment_status",
    "test_1",
    "test_2",
    "group_work",
    "project_work",
    "exam_score",
    "ca_score",
    "exam_component",
    "final_score",
    "grade",
    "grade_description",
    "attendance",
    "conduct",
    "interest",
    "teacher_remark",
    "source_filename",
    "source_row",
]


def available_terms_ordered(terms_present) -> list[str]:
    """Sort a collection of term labels using the canonical First/Second/Third order."""
    order = {label: i for i, label in enumerate(TERM_LABELS)}
    return sorted(set(terms_present), key=lambda t: order.get(t, len(order)))


def combine_terms(parsed_terms: list[ParsedTerm], match_result: MatchResult) -> pd.DataFrame:
    """Flatten accepted terms' records into one long DataFrame with a cross-term student_key."""
    rows = []
    for pt in parsed_terms:
        if not pt.accepted:
            continue
        for record in pt.records:
            row = asdict(record)
            key = match_result.key_by_term_name.get((pt.term, record.student_name_normalized))
            row["student_key"] = key
            row["matched_display_name"] = match_result.display_name_by_key.get(key, record.student_name)
            rows.append(row)
    if not rows:
        return pd.DataFrame(columns=ASSESSMENT_COLUMNS)
    return pd.DataFrame(rows, columns=ASSESSMENT_COLUMNS)


def assign_status(term_average: float, subjects_below_50: int) -> str:
    """Section 15 default single-term status rules, first-match-wins in the documented order."""
    if term_average < PASS_MARK or subjects_below_50 >= URGENT_SUPPORT_SUBJECT_COUNT:
        return "Urgent Support"
    if (
        MONITOR_AVERAGE_RANGE[0] <= term_average <= MONITOR_AVERAGE_RANGE[1]
        or MONITOR_SUBJECT_COUNT_RANGE[0] <= subjects_below_50 <= MONITOR_SUBJECT_COUNT_RANGE[1]
    ):
        return "Monitor"
    if term_average >= STRONG_AVERAGE_THRESHOLD:
        return "Strong"
    return "On Track"


def assign_trend(earliest_average: float, latest_average: float) -> str:
    delta = latest_average - earliest_average
    if delta >= IMPROVING_DELTA:
        return "Improving"
    if delta <= DECLINING_DELTA:
        return "Declining"
    return "Stable"


def student_term_summary(df: pd.DataFrame) -> pd.DataFrame:
    """One row per (student, term) that had at least one assessed subject.

    Students who are genuinely unassessed for a term contribute zero rows here by
    construction, which is how they are excluded from class/subject averages.
    """
    if df.empty:
        return pd.DataFrame(
            columns=[
                "student_key",
                "matched_display_name",
                "term",
                "academic_year",
                "class_name",
                "term_average",
                "ca_average",
                "exam_average",
                "ca_minus_exam_gap",
                "subjects_assessed_count",
                "subjects_below_50",
                "strongest_subject",
                "strongest_subject_score",
                "weakest_subject",
                "weakest_subject_score",
                "variability",
                "attendance",
                "status",
            ]
        )

    assessed = df[df["assessment_status"] == "assessed"].copy()
    attendance_by_key = (
        df.dropna(subset=["attendance"])
        .groupby(["student_key", "term"])["attendance"]
        .first()
    )

    rows = []
    for (student_key, term), group in assessed.groupby(["student_key", "term"]):
        final_scores = group["final_score"]
        strongest_idx = final_scores.idxmax()
        weakest_idx = final_scores.idxmin()
        term_average = final_scores.mean()
        subjects_below_50 = int((final_scores < 50).sum())
        rows.append(
            {
                "student_key": student_key,
                "matched_display_name": group["matched_display_name"].iloc[0],
                "term": term,
                "academic_year": group["academic_year"].iloc[0],
                "class_name": group["class_name"].iloc[0],
                "term_average": term_average,
                "ca_average": (group["ca_score"] * 2).mean(),
                "exam_average": (group["exam_component"] * 2).mean(),
                "ca_minus_exam_gap": (group["ca_score"] * 2).mean() - (group["exam_component"] * 2).mean(),
                "subjects_assessed_count": len(group),
                "subjects_below_50": subjects_below_50,
                "strongest_subject": group.loc[strongest_idx, "subject"],
                "strongest_subject_score": group.loc[strongest_idx, "final_score"],
                "weakest_subject": group.loc[weakest_idx, "subject"],
                "weakest_subject_score": group.loc[weakest_idx, "final_score"],
                "variability": final_scores.std(ddof=1) if len(group) >= 2 else np.nan,
                "attendance": attendance_by_key.get((student_key, term)),
                "status": assign_status(term_average, subjects_below_50),
            }
        )

    result = pd.DataFrame(rows)
    return result


def subject_term_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Subject averages using assessed pupils only (Section 13)."""
    if df.empty:
        return pd.DataFrame(
            columns=["term", "subject", "subject_group", "average", "median", "highest", "lowest", "pass_rate", "assessed_count"]
        )
    assessed = df[df["assessment_status"] == "assessed"]
    grouped = assessed.groupby(["term", "subject", "subject_group"])["final_score"]
    summary = grouped.agg(
        average="mean",
        median="median",
        highest="max",
        lowest="min",
        assessed_count="count",
    ).reset_index()
    pass_rate = grouped.apply(lambda s: (s >= PASS_MARK).mean()).reset_index(name="pass_rate")
    summary = summary.merge(pass_rate, on=["term", "subject", "subject_group"])
    return summary


def student_overview(student_summary: pd.DataFrame) -> pd.DataFrame:
    """One row per student: earliest/latest term average, change, and trend."""
    if student_summary.empty:
        return pd.DataFrame(
            columns=[
                "student_key",
                "matched_display_name",
                "terms_present",
                "earliest_term",
                "latest_term",
                "earliest_average",
                "latest_average",
                "change",
                "trend",
            ]
        )

    rows = []
    for student_key, group in student_summary.groupby("student_key"):
        terms_present = available_terms_ordered(group["term"].unique())
        if not terms_present:
            continue
        earliest_term, latest_term = terms_present[0], terms_present[-1]
        earliest_average = group.loc[group["term"] == earliest_term, "term_average"].iloc[0]
        latest_average = group.loc[group["term"] == latest_term, "term_average"].iloc[0]
        multi_term = len(terms_present) >= 2
        rows.append(
            {
                "student_key": student_key,
                "matched_display_name": group["matched_display_name"].iloc[0],
                "terms_present": terms_present,
                "earliest_term": earliest_term,
                "latest_term": latest_term,
                "earliest_average": earliest_average,
                "latest_average": latest_average,
                "change": (latest_average - earliest_average) if multi_term else None,
                "trend": assign_trend(earliest_average, latest_average) if multi_term else None,
            }
        )
    return pd.DataFrame(rows)


def class_term_kpis(student_summary: pd.DataFrame, subject_summary: pd.DataFrame, term: str) -> dict:
    """Section 11 single-term KPI card values."""
    subset = student_summary[student_summary["term"] == term]
    subj_subset = subject_summary[subject_summary["term"] == term]

    if subset.empty:
        return {
            "assessed_students": 0,
            "class_average": None,
            "median_score": None,
            "pass_rate": None,
            "students_needing_support": 0,
            "strongest_subject": None,
        }

    strongest_subject = None
    if not subj_subset.empty:
        strongest_subject = subj_subset.loc[subj_subset["average"].idxmax(), "subject"]

    return {
        "assessed_students": len(subset),
        "class_average": subset["term_average"].mean(),
        "median_score": subset["term_average"].median(),
        "pass_rate": (subset["term_average"] >= PASS_MARK).mean(),
        "students_needing_support": int((subset["status"] == "Urgent Support").sum()),
        "strongest_subject": strongest_subject,
    }


def class_all_terms_kpis(student_summary: pd.DataFrame, subject_summary: pd.DataFrame) -> dict:
    """Section 11 "All Available Terms" KPI card values."""
    overview = student_overview(student_summary)
    if overview.empty:
        return {
            "matched_students": 0,
            "latest_class_average": None,
            "average_change": None,
            "number_improving": 0,
            "number_declining": 0,
            "subject_with_greatest_improvement": None,
        }

    terms_present = available_terms_ordered(student_summary["term"].unique())
    latest_term = terms_present[-1]
    earliest_term = terms_present[0]
    latest_kpis = class_term_kpis(student_summary, subject_summary, latest_term)

    multi_term = overview.dropna(subset=["change"])
    average_change = multi_term["change"].mean() if not multi_term.empty else None
    number_improving = int((overview["trend"] == "Improving").sum())
    number_declining = int((overview["trend"] == "Declining").sum())

    subject_with_greatest_improvement = None
    if earliest_term != latest_term:
        earliest_subjects = subject_summary[subject_summary["term"] == earliest_term].set_index("subject")["average"]
        latest_subjects = subject_summary[subject_summary["term"] == latest_term].set_index("subject")["average"]
        common = earliest_subjects.index.intersection(latest_subjects.index)
        if len(common) > 0:
            deltas = (latest_subjects.loc[common] - earliest_subjects.loc[common]).sort_values(ascending=False)
            if len(deltas) > 0 and deltas.iloc[0] > 0:
                subject_with_greatest_improvement = deltas.index[0]

    return {
        "matched_students": student_summary["student_key"].nunique(),
        "latest_class_average": latest_kpis["class_average"],
        "average_change": average_change,
        "number_improving": number_improving,
        "number_declining": number_declining,
        "subject_with_greatest_improvement": subject_with_greatest_improvement,
    }


def compute_attendance_percentage(attendance: pd.Series, max_attendance: float | None) -> pd.Series:
    """attendance / max_attendance * 100, or an all-missing Series if the denominator is invalid.

    `Source` does not provide an attendance denominator (see IMPLEMENTATION_PLAN.md 1.5), so in
    practice `max_attendance` is always None today. This helper exists so the "invalid
    denominator" path is explicit and tested rather than silently producing a wrong percentage
    (e.g. dividing by zero, or treating the raw count as if it were already a percentage).
    """
    if max_attendance is None or max_attendance <= 0:
        return pd.Series(np.nan, index=attendance.index)
    return (attendance / max_attendance) * 100


def scatter_dataset(student_summary: pd.DataFrame, overview: pd.DataFrame, term: str) -> pd.DataFrame:
    """One row per assessed student for the given term, with every Pattern Explorer metric.

    Section 12: "each dot represents one student" -- this is exactly one row per student,
    guaranteed by student_term_summary already being deduplicated on (student_key, term).
    """
    subset = student_summary[student_summary["term"] == term].copy()
    if subset.empty or overview.empty:
        return subset
    change_by_key = overview.set_index("student_key")["change"]
    subset["change_from_earliest_to_latest"] = subset["student_key"].map(change_by_key)
    return subset
