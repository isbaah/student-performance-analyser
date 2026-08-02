"""Deterministic, rule-based student insights (Section 14).

Every sentence here is generated from a plain, documented threshold applied to already
calculated scores. Nothing here infers ability, effort, disability, home circumstances, or
anything about the student as a person -- only what their recorded scores show.
"""

from __future__ import annotations

import pandas as pd

from student_analyser.config import (
    ATTENDANCE_CONCERN_THRESHOLD_PCT,
    CA_EXAM_GAP_INSIGHT_THRESHOLD,
    PASS_MARK,
    PERSISTENT_LOW_SCORE_MIN_TERMS,
    STRONGEST_SUBJECTS_COUNT,
    SUPPORT_SUBJECTS_COUNT,
    UNEVEN_PROFILE_STD_THRESHOLD,
    VS_CLASS_AVERAGE_GAP_THRESHOLD,
)


def _subject_label(code: str) -> str:
    return code.replace("_", " ").title() if code else code


def strongest_subjects_insight(term_subject_rows: pd.DataFrame, *, student_name: str, term: str) -> dict | None:
    assessed = term_subject_rows.dropna(subset=["final_score"])
    if assessed.empty:
        return None
    top = assessed.nlargest(STRONGEST_SUBJECTS_COUNT, "final_score")
    parts = [f"{_subject_label(r.subject)} ({r.final_score:.0f})" for r in top.itertuples()]
    return {
        "category": "strengths",
        "text": f"In {term}, {student_name}'s strongest subjects were {', '.join(parts)}.",
    }


def support_subjects_insight(term_subject_rows: pd.DataFrame, *, student_name: str, term: str) -> dict | None:
    assessed = term_subject_rows.dropna(subset=["final_score"])
    below = assessed[assessed["final_score"] < PASS_MARK].nsmallest(SUPPORT_SUBJECTS_COUNT, "final_score")
    if below.empty:
        return None
    parts = [f"{_subject_label(r.subject)} ({r.final_score:.0f})" for r in below.itertuples()]
    return {
        "category": "support",
        "text": f"In {term}, {student_name} may benefit from extra support in {', '.join(parts)}.",
    }


def vs_class_average_insights(
    term_subject_rows: pd.DataFrame, class_subject_term_summary: pd.DataFrame, *, student_name: str, term: str
) -> list[dict]:
    assessed = term_subject_rows.dropna(subset=["final_score"]).set_index("subject")
    class_avg = class_subject_term_summary.set_index("subject")["average"]
    above, below = [], []
    for subject, row in assessed.iterrows():
        if subject not in class_avg.index:
            continue
        diff = row["final_score"] - class_avg.loc[subject]
        if diff >= VS_CLASS_AVERAGE_GAP_THRESHOLD:
            above.append(f"{_subject_label(subject)} (+{diff:.0f})")
        elif diff <= -VS_CLASS_AVERAGE_GAP_THRESHOLD:
            below.append(f"{_subject_label(subject)} ({diff:.0f})")

    insights = []
    if above:
        insights.append(
            {
                "category": "above_class_average",
                "text": f"In {term}, {student_name} scored well above the class average in {', '.join(above)}.",
            }
        )
    if below:
        insights.append(
            {
                "category": "below_class_average",
                "text": f"In {term}, {student_name} scored well below the class average in {', '.join(below)}.",
            }
        )
    return insights


def largest_change_insights(
    earliest_subject_rows: pd.DataFrame,
    latest_subject_rows: pd.DataFrame,
    *,
    student_name: str,
    earliest_term: str,
    latest_term: str,
) -> list[dict]:
    if earliest_term == latest_term:
        return []
    earliest = earliest_subject_rows.dropna(subset=["final_score"]).set_index("subject")["final_score"]
    latest = latest_subject_rows.dropna(subset=["final_score"]).set_index("subject")["final_score"]
    common = earliest.index.intersection(latest.index)
    if len(common) == 0:
        return []
    deltas = (latest.loc[common] - earliest.loc[common]).sort_values()
    insights = []
    biggest_decline = deltas.iloc[0]
    biggest_improvement = deltas.iloc[-1]
    if biggest_improvement > 0:
        subject = deltas.index[-1]
        insights.append(
            {
                "category": "largest_improvement",
                "text": (
                    f"{student_name}'s biggest improvement was in {_subject_label(subject)}: "
                    f"{earliest.loc[subject]:.0f} in {earliest_term} to {latest.loc[subject]:.0f} in {latest_term}."
                ),
            }
        )
    if biggest_decline < 0 and deltas.index[0] != (deltas.index[-1] if biggest_improvement > 0 else None):
        subject = deltas.index[0]
        insights.append(
            {
                "category": "largest_decline",
                "text": (
                    f"{student_name}'s biggest decline was in {_subject_label(subject)}: "
                    f"{earliest.loc[subject]:.0f} in {earliest_term} to {latest.loc[subject]:.0f} in {latest_term}."
                ),
            }
        )
    return insights


def persistent_low_scores_insight(all_terms_subject_rows: pd.DataFrame, *, student_name: str) -> dict | None:
    assessed = all_terms_subject_rows.dropna(subset=["final_score"])
    if assessed.empty:
        return None
    low = assessed[assessed["final_score"] < PASS_MARK]
    counts = low.groupby("subject")["term"].nunique()
    persistent = counts[counts >= PERSISTENT_LOW_SCORE_MIN_TERMS]
    if persistent.empty:
        return None
    parts = [f"{_subject_label(s)} ({n} terms)" for s, n in persistent.items()]
    return {
        "category": "persistent_low_scores",
        "text": f"{student_name} has scored below a pass mark repeatedly in {', '.join(parts)}.",
    }


def ca_exam_gap_insight(term_subject_rows: pd.DataFrame, *, student_name: str, term: str) -> dict | None:
    assessed = term_subject_rows.dropna(subset=["ca_score", "exam_component"])
    if assessed.empty:
        return None
    gaps = (assessed["ca_score"] * 2) - (assessed["exam_component"] * 2)
    wide = assessed.assign(gap=gaps)
    wide = wide[wide["gap"].abs() >= CA_EXAM_GAP_INSIGHT_THRESHOLD]
    if wide.empty:
        return None
    parts = []
    for row in wide.itertuples():
        higher = "continuous assessment" if row.gap > 0 else "examination"
        parts.append(f"{_subject_label(row.subject)} ({higher} higher by {abs(row.gap):.0f})")
    return {
        "category": "ca_exam_gap",
        "text": f"In {term}, {student_name} has a notable gap between CA and examination scores in {', '.join(parts)}.",
    }


def uneven_profile_insight(term_subject_rows: pd.DataFrame, *, student_name: str, term: str) -> dict | None:
    assessed = term_subject_rows.dropna(subset=["final_score"])
    if len(assessed) < 2:
        return None
    std = assessed["final_score"].std(ddof=1)
    if std < UNEVEN_PROFILE_STD_THRESHOLD:
        return None
    return {
        "category": "uneven_profile",
        "text": (
            f"In {term}, {student_name}'s scores vary a lot between subjects (spread of {std:.0f} points), "
            "suggesting an uneven subject profile rather than consistent performance."
        ),
    }


def attendance_concern_insight(
    attendance: float | None, max_attendance: float | None, *, student_name: str, term: str
) -> dict | None:
    if attendance is None or max_attendance is None or max_attendance <= 0:
        return None
    percentage = (attendance / max_attendance) * 100
    if percentage >= ATTENDANCE_CONCERN_THRESHOLD_PCT:
        return None
    return {
        "category": "attendance_concern",
        "text": f"In {term}, {student_name}'s attendance was {percentage:.0f}%, below the {ATTENDANCE_CONCERN_THRESHOLD_PCT:.0f}% comparison threshold.",
    }


def generate_student_insights(
    *,
    student_name: str,
    selected_term: str,
    all_terms_subject_rows: pd.DataFrame,
    class_subject_term_summary: pd.DataFrame,
    earliest_term: str | None = None,
    latest_term: str | None = None,
    max_attendance: float | None = None,
) -> list[dict]:
    """Assemble every applicable insight for one student. Order matches Section 14's list."""
    insights: list[dict] = []

    term_rows = all_terms_subject_rows[all_terms_subject_rows["term"] == selected_term]

    strongest = strongest_subjects_insight(term_rows, student_name=student_name, term=selected_term)
    if strongest:
        insights.append(strongest)

    support = support_subjects_insight(term_rows, student_name=student_name, term=selected_term)
    if support:
        insights.append(support)

    insights.extend(vs_class_average_insights(term_rows, class_subject_term_summary, student_name=student_name, term=selected_term))

    if earliest_term and latest_term and earliest_term != latest_term:
        earliest_rows = all_terms_subject_rows[all_terms_subject_rows["term"] == earliest_term]
        latest_rows = all_terms_subject_rows[all_terms_subject_rows["term"] == latest_term]
        insights.extend(
            largest_change_insights(
                earliest_rows, latest_rows, student_name=student_name, earliest_term=earliest_term, latest_term=latest_term
            )
        )

    persistent = persistent_low_scores_insight(all_terms_subject_rows, student_name=student_name)
    if persistent:
        insights.append(persistent)

    gap = ca_exam_gap_insight(term_rows, student_name=student_name, term=selected_term)
    if gap:
        insights.append(gap)

    uneven = uneven_profile_insight(term_rows, student_name=student_name, term=selected_term)
    if uneven:
        insights.append(uneven)

    attendance_value = term_rows["attendance"].dropna().iloc[0] if not term_rows["attendance"].dropna().empty else None
    attendance_insight = attendance_concern_insight(attendance_value, max_attendance, student_name=student_name, term=selected_term)
    if attendance_insight:
        insights.append(attendance_insight)

    return insights
