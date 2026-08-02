import openpyxl
import pandas as pd

from student_analyser.analytics import combine_terms, student_term_summary, subject_term_summary
from student_analyser.exports import build_combined_workbook, build_data_quality_dataframe, dataframe_to_csv_buffer
from student_analyser.matching import build_student_keys
from student_analyser.outliers import compute_pattern_flags
from student_analyser.parser import parse_workbook
from workbook_builder import build_workbook, full_marks

REQUIRED_SHEETS = ["Assessments", "Student Term Summary", "Subject Term Summary", "Pattern Flags", "Data Quality"]


def _pipeline():
    students = [{"name": f"STUDENT {i}", "marks": {"Numeracy": full_marks(), "Science": full_marks()}, "attendance": 60} for i in range(5)]
    data = build_workbook(students, subjects=["Numeracy", "Science"])
    pt = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    match_result = build_student_keys({"First Term": [r.student_name for r in pt.records]})
    df = combine_terms([pt], match_result)
    summary = student_term_summary(df)
    subj = subject_term_summary(df)
    from student_analyser.analytics import student_overview

    overview = student_overview(summary)
    flags = compute_pattern_flags(summary, overview, term=None)
    quality = build_data_quality_dataframe([pt])
    return df, summary, subj, flags, quality


def test_export_workbook_contains_all_required_sheets():
    df, summary, subj, flags, quality = _pipeline()
    buffer = build_combined_workbook(df, summary, subj, flags, quality)
    workbook = openpyxl.load_workbook(buffer)
    assert set(workbook.sheetnames) == set(REQUIRED_SHEETS)


def test_assessments_sheet_has_expected_row_count():
    df, summary, subj, flags, quality = _pipeline()
    buffer = build_combined_workbook(df, summary, subj, flags, quality)
    workbook = openpyxl.load_workbook(buffer)
    ws = workbook["Assessments"]
    # header + 5 students * 2 subjects
    assert ws.max_row == 1 + 5 * 2


def test_csv_buffers_round_trip():
    _df, summary, subj, _flags, _quality = _pipeline()
    csv_buffer = dataframe_to_csv_buffer(summary)
    read_back = pd.read_csv(csv_buffer)
    assert len(read_back) == len(summary)

    subj_buffer = dataframe_to_csv_buffer(subj)
    subj_back = pd.read_csv(subj_buffer)
    assert len(subj_back) == len(subj)


def test_data_quality_dataframe_reflects_parsed_issues():
    students = [{"name": "DUP", "marks": {"Numeracy": full_marks()}}, {"name": "DUP", "marks": {"Numeracy": full_marks()}}]
    data = build_workbook(students, subjects=["Numeracy"])
    pt = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    quality = build_data_quality_dataframe([pt])
    assert (quality["category"] == "duplicate_name").any()
