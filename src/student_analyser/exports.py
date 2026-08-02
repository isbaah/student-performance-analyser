"""Excel and CSV export builders (Section 17). Everything stays in memory (io.BytesIO) -- no
server file paths are ever exposed to the browser.
"""

from __future__ import annotations

import io

import pandas as pd

from student_analyser.models import ParsedTerm, ValidationIssue

EXPORT_ASSESSMENT_COLUMNS = [
    "academic_year",
    "class_name",
    "term",
    "student_key",
    "matched_display_name",
    "student_name",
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


def build_data_quality_dataframe(
    parsed_terms: list[ParsedTerm], cross_term_issues: list[ValidationIssue] | None = None
) -> pd.DataFrame:
    rows = [issue.as_dict() for pt in parsed_terms for issue in pt.issues]
    rows.extend(issue.as_dict() for issue in (cross_term_issues or []))
    columns = ["severity", "category", "term", "filename", "worksheet", "row", "student_name", "subject", "field", "message"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns)


def build_combined_workbook(
    assessments_df: pd.DataFrame,
    student_summary: pd.DataFrame,
    subject_summary: pd.DataFrame,
    pattern_flags: pd.DataFrame,
    data_quality: pd.DataFrame,
) -> io.BytesIO:
    """Build combined_student_results.xlsx with all five required sheets."""
    buffer = io.BytesIO()
    export_columns = [c for c in EXPORT_ASSESSMENT_COLUMNS if c in assessments_df.columns]
    with pd.ExcelWriter(buffer, engine="xlsxwriter") as writer:
        assessments_df.reindex(columns=export_columns).to_excel(writer, sheet_name="Assessments", index=False)
        student_summary.to_excel(writer, sheet_name="Student Term Summary", index=False)
        subject_summary.to_excel(writer, sheet_name="Subject Term Summary", index=False)
        pattern_flags.to_excel(writer, sheet_name="Pattern Flags", index=False)
        data_quality.to_excel(writer, sheet_name="Data Quality", index=False)
    buffer.seek(0)
    return buffer


def dataframe_to_csv_buffer(df: pd.DataFrame) -> io.BytesIO:
    buffer = io.BytesIO()
    df.to_csv(buffer, index=False)
    buffer.seek(0)
    return buffer
