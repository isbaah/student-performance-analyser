import numpy as np
import pandas as pd
import pytest

from student_analyser.analytics import (
    assign_status,
    assign_trend,
    class_all_terms_kpis,
    class_term_kpis,
    combine_terms,
    compute_attendance_percentage,
    student_overview,
    student_term_summary,
    subject_term_summary,
)
from student_analyser.matching import build_student_keys
from student_analyser.parser import parse_workbook
from workbook_builder import build_workbook, full_marks

SUBJECTS = ["Numeracy", "Science", "Ghanaian lang. (Ga)", "Ghanaian Lang, (Twi)"]


def _term(students, term, filename):
    data = build_workbook(students, subjects=SUBJECTS)
    return parse_workbook(data, filename=filename, term=term, academic_year="2025/2026", class_name="Grade Six")


def _combined(parsed_terms):
    names_by_term = {}
    for pt in parsed_terms:
        names_by_term[pt.term] = sorted({r.student_name for r in pt.records})
    match_result = build_student_keys(names_by_term)
    return combine_terms(parsed_terms, match_result), match_result


class TestAssignStatus:
    def test_urgent_support_by_low_average(self):
        assert assign_status(40, 0) == "Urgent Support"

    def test_urgent_support_by_subject_count_even_with_high_average(self):
        assert assign_status(80, 4) == "Urgent Support"

    def test_monitor_by_average_range(self):
        assert assign_status(55, 0) == "Monitor"

    def test_monitor_by_subject_count(self):
        assert assign_status(70, 2) == "Monitor"

    def test_strong(self):
        assert assign_status(80, 0) == "Strong"

    def test_on_track_otherwise(self):
        assert assign_status(65, 0) == "On Track"


class TestAssignTrend:
    def test_improving_at_exact_threshold(self):
        assert assign_trend(50, 55) == "Improving"

    def test_declining_at_exact_threshold(self):
        assert assign_trend(60, 55) == "Declining"

    def test_stable_within_band(self):
        assert assign_trend(60, 63) == "Stable"


def _student(name, marks_by_subject, attendance=60):
    return {
        "name": name,
        "marks": marks_by_subject,
        "attendance": attendance,
        "conduct": "Good",
        "interest": "Sport",
        "remark": "Fine",
    }


class TestStudentTermSummary:
    def test_unassessed_student_excluded_from_summary_and_class_average(self):
        assessed_marks = {s: full_marks() for s in SUBJECTS}
        blank_marks = {s: [None] * 5 for s in SUBJECTS}
        students = [_student("ASSESSED PUPIL", assessed_marks), _student("UNASSESSED PUPIL", blank_marks)]
        pt = _term(students, "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        assert "UNASSESSED PUPIL" not in set(summary["matched_display_name"])
        assert "ASSESSED PUPIL" in set(summary["matched_display_name"])

    def test_term_average_excludes_missing_subject(self):
        marks = {s: full_marks() for s in SUBJECTS}
        marks["Science"] = [None] * 5  # not_assessed, must not drag the average toward 0
        pt = _term([_student("SOLO", marks)], "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        row = summary.iloc[0]
        # full_marks() -> ca=43, exam_component=35, final=78 for each of the 3 remaining subjects
        assert row["subjects_assessed_count"] == 3
        assert row["term_average"] == pytest.approx(78.0)

    def test_ca_and_exam_averages(self):
        marks = {s: full_marks() for s in SUBJECTS}
        pt = _term([_student("SOLO", marks)], "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        row = summary.iloc[0]
        # ca_score=43 -> ca_average (x2) = 86; exam_component=35 -> exam_average (x2) = 70
        assert row["ca_average"] == pytest.approx(86.0)
        assert row["exam_average"] == pytest.approx(70.0)
        assert row["ca_minus_exam_gap"] == pytest.approx(16.0)

    def test_variability_is_sample_std_of_final_scores(self):
        marks = {
            "Numeracy": full_marks(test_1=100, test_2=30, group_work=20, project_work=20, exam_score=100),  # final=100
            "Science": full_marks(test_1=0, test_2=0, group_work=0, project_work=0, exam_score=0),  # final=0
        }
        pt = _term([_student("SOLO", marks)], "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        row = summary.iloc[0]
        expected_std = pd.Series([100.0, 0.0]).std(ddof=1)
        assert row["variability"] == pytest.approx(expected_std)

    def test_subjects_below_50_and_strongest_weakest(self):
        marks = {
            "Numeracy": full_marks(test_1=100, test_2=30, group_work=20, project_work=20, exam_score=100),  # final=100
            "Science": full_marks(test_1=0, test_2=0, group_work=0, project_work=0, exam_score=0),  # final=0
        }
        pt = _term([_student("SOLO", marks)], "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        row = summary.iloc[0]
        assert row["subjects_below_50"] == 1
        assert row["strongest_subject"] == "NUMERACY"
        assert row["weakest_subject"] == "SCIENCE"


class TestSubjectTermSummary:
    def test_subject_average_uses_only_assessed_pupils(self):
        # One student blank in Ga (spec: Ga/Twi alternatives), other assessed in both.
        student_a_marks = {s: full_marks() for s in SUBJECTS}
        student_a_marks["Ghanaian lang. (Ga)"] = [None] * 5
        student_b_marks = {s: full_marks() for s in SUBJECTS}
        pt = _term([_student("A", student_a_marks), _student("B", student_b_marks)], "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        subj_summary = subject_term_summary(df)
        ga_row = subj_summary[subj_summary["subject"] == "GA"].iloc[0]
        assert ga_row["assessed_count"] == 1


class TestClassKpis:
    def test_class_term_kpis_basic(self):
        marks = {s: full_marks() for s in SUBJECTS}
        students = [_student(f"STUDENT {i}", marks) for i in range(5)]
        pt = _term(students, "First Term", "t1.xlsx")
        df, _match = _combined([pt])
        summary = student_term_summary(df)
        subj_summary = subject_term_summary(df)
        kpis = class_term_kpis(summary, subj_summary, "First Term")
        assert kpis["assessed_students"] == 5
        assert kpis["class_average"] == pytest.approx(78.0)
        assert kpis["pass_rate"] == pytest.approx(1.0)
        assert kpis["students_needing_support"] == 0

    def test_all_terms_kpis_change_and_trends(self):
        low_marks = {s: full_marks(test_1=40, test_2=10, group_work=8, project_work=8, exam_score=40) for s in SUBJECTS}
        high_marks = {s: full_marks(test_1=100, test_2=30, group_work=20, project_work=20, exam_score=100) for s in SUBJECTS}
        term1 = _term([_student("IMPROVER", low_marks)], "First Term", "t1.xlsx")
        term2 = _term([_student("IMPROVER", high_marks)], "Second Term", "t2.xlsx")
        df, _match = _combined([term1, term2])
        summary = student_term_summary(df)
        subj_summary = subject_term_summary(df)
        overview = student_overview(summary)
        assert overview.iloc[0]["trend"] == "Improving"

        kpis = class_all_terms_kpis(summary, subj_summary)
        assert kpis["matched_students"] == 1
        assert kpis["number_improving"] == 1
        assert kpis["number_declining"] == 0
        assert kpis["average_change"] > 0


class TestAttendancePercentage:
    def test_none_denominator_returns_all_missing(self):
        attendance = pd.Series([60, 65, 70])
        result = compute_attendance_percentage(attendance, None)
        assert result.isna().all()

    def test_zero_denominator_does_not_raise_and_returns_missing(self):
        attendance = pd.Series([60, 65, 70])
        result = compute_attendance_percentage(attendance, 0)
        assert result.isna().all()

    def test_valid_denominator_computes_percentage(self):
        attendance = pd.Series([50.0])
        result = compute_attendance_percentage(attendance, 100)
        assert result.iloc[0] == pytest.approx(50.0)
