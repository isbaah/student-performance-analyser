import io
from pathlib import Path

import openpyxl
import pytest
from openpyxl.utils import column_index_from_string

from student_analyser.config import FALLBACK_OTHERS_COLUMNS, FALLBACK_SUBJECT_BLOCKS
from student_analyser.parser import canonical_subject, parse_workbook
from workbook_builder import DEFAULT_SUBJECTS, build_workbook, full_marks

SAMPLE_DATA_DIR = Path(__file__).resolve().parent.parent / "sample_data"


def _one_student(name="ADA LOVELACE", **overrides):
    marks = {subject: full_marks() for subject in DEFAULT_SUBJECTS}
    student = {
        "name": name,
        "marks": marks,
        "attendance": 65,
        "conduct": "Good",
        "interest": "Enjoys reading",
        "remark": "Keep it up",
    }
    student.update(overrides)
    return student


def test_parses_all_default_subject_blocks_via_headers():
    data = build_workbook([_one_student()])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")

    assert result.accepted is True
    assert result.detection_method == "header"
    assert result.subjects_found == len(DEFAULT_SUBJECTS)
    assert len(result.records) == len(DEFAULT_SUBJECTS)
    codes = {block.subject for block in result.subject_blocks}
    assert codes == {"LITERACY", "NUMERACY", "SCIENCE", "FRENCH", "HISTORY", "GA", "TWI", "RME", "COMPUTING", "CREATIVE_ARTS", "CAREER_TECH", "PE"}


def test_ga_and_twi_share_a_subject_group_but_stay_separate_subjects():
    data = build_workbook([_one_student()])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    ga = next(b for b in result.subject_blocks if b.subject == "GA")
    twi = next(b for b in result.subject_blocks if b.subject == "TWI")
    assert ga.subject_group == twi.subject_group == "GHANAIAN_LANGUAGE"
    assert ga.subject != twi.subject


def test_header_field_suffix_digits_are_stripped():
    # build_workbook() suffixes every field header after the first block with a digit, exactly
    # like the real workbooks (Table1's auto-uniquified column names). Detection must still work.
    data = build_workbook([_one_student()], suffix_digits=True)
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.detection_method == "header"
    assert result.subjects_found == len(DEFAULT_SUBJECTS)


def test_blank_trailing_rows_and_average_row_are_excluded():
    students = [_one_student("STUDENT ONE"), _one_student("STUDENT TWO")]
    trailing = [
        [None],
        [None],
        [None],
        ["AVERAGE"],
        ["INSTRUCTIONS FOR USE"],
    ]
    data = build_workbook(students, trailing_rows=trailing)
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.students_found == 2
    names = {r.student_name for r in result.records}
    assert "AVERAGE" not in names
    assert "INSTRUCTIONS FOR USE" not in names


def test_single_blank_gap_row_does_not_stop_scanning():
    # One or two blank rows in the middle of real data (a gap, not the end of the sheet)
    # must not stop scanning -- only MAX_CONSECUTIVE_BLANK_ROWS (3) or more does.
    wb_bytes = build_workbook([_one_student("STUDENT ONE")], trailing_rows=[[None], [None]])
    workbook = openpyxl.load_workbook(io.BytesIO(wb_bytes))
    ws = workbook["Source"]
    student_two = _one_student("STUDENT TWO")
    ws.cell(row=6, column=1, value=student_two["name"])
    for subject in DEFAULT_SUBJECTS:
        start_col = 2 + DEFAULT_SUBJECTS.index(subject) * 5
        for offset, value in enumerate(full_marks()):
            ws.cell(row=6, column=start_col + offset, value=value)

    buffer = io.BytesIO()
    workbook.save(buffer)
    result = parse_workbook(buffer.getvalue(), filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.students_found == 2


def test_fully_blank_subject_is_not_assessed():
    student = _one_student()
    student["marks"]["Science"] = [None, None, None, None, None]
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    science_record = next(r for r in result.records if r.subject == "SCIENCE")
    assert science_record.assessment_status == "not_assessed"
    assert science_record.final_score is None


def test_partial_subject_is_incomplete_and_warns():
    student = _one_student()
    student["marks"]["Science"] = [80, 25, 18, None, 70]
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    science_record = next(r for r in result.records if r.subject == "SCIENCE")
    assert science_record.assessment_status == "incomplete"
    assert science_record.final_score is None
    assert any(i.category == "incomplete_subject" for i in result.issues)


def test_third_term_style_fully_unassessed_student_not_treated_as_zero():
    unassessed = _one_student("UNASSESSED PUPIL")
    unassessed["marks"] = {subject: [None, None, None, None, None] for subject in DEFAULT_SUBJECTS}
    data = build_workbook([_one_student("ASSESSED PUPIL"), unassessed])
    result = parse_workbook(data, filename="t3.xlsx", term="Third Term", academic_year="2025/2026", class_name="Grade Six")
    pupil_records = [r for r in result.records if r.student_name == "UNASSESSED PUPIL"]
    assert all(r.assessment_status == "not_assessed" for r in pupil_records)
    assert all(r.final_score is None for r in pupil_records)
    assert any(i.category == "unassessed_student" and i.student_name == "UNASSESSED PUPIL" for i in result.issues)


def test_ga_blank_twi_filled_is_not_a_failure():
    student = _one_student()
    student["marks"]["Ghanaian lang. (Ga)"] = [None, None, None, None, None]
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    ga_record = next(r for r in result.records if r.subject == "GA")
    twi_record = next(r for r in result.records if r.subject == "TWI")
    assert ga_record.assessment_status == "not_assessed"
    assert twi_record.assessment_status == "assessed"
    assert not any(i.category == "both_ga_twi" for i in result.issues)


def test_both_ga_and_twi_assessed_raises_warning_but_keeps_both():
    student = _one_student()  # both filled by default via full_marks()
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    ga_record = next(r for r in result.records if r.subject == "GA")
    twi_record = next(r for r in result.records if r.subject == "TWI")
    assert ga_record.assessment_status == "assessed"
    assert twi_record.assessment_status == "assessed"
    assert any(i.category == "both_ga_twi" for i in result.issues)


@pytest.mark.parametrize(
    "field,value",
    [
        ("test_1", 150),
        ("test_2", 40),
        ("group_work", 25),
        ("project_work", 25),
        ("exam_score", 120),
    ],
)
def test_out_of_range_marks_raise_error(field, value):
    order = ["test_1", "test_2", "group_work", "project_work", "exam_score"]
    marks = full_marks()
    marks[order.index(field)] = value
    student = _one_student()
    student["marks"]["Science"] = marks
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert any(i.category == "out_of_range" and i.field == field for i in result.issues)


def test_non_numeric_value_treated_as_missing_not_zero():
    student = _one_student()
    student["marks"]["Science"] = [80, 25, 18, "N/A", 70]
    data = build_workbook([student])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    science_record = next(r for r in result.records if r.subject == "SCIENCE")
    assert science_record.project_work is None
    assert science_record.assessment_status == "incomplete"
    assert any(i.category == "non_numeric" for i in result.issues)


def test_duplicate_names_within_term_flagged():
    data = build_workbook([_one_student("SAME NAME"), _one_student("SAME NAME")])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert any(i.category == "duplicate_name" for i in result.issues)


@pytest.mark.parametrize("sheet_name", ["Source", "Source ", " source", "SOURCE", "  Source  "])
def test_source_sheet_matched_case_and_whitespace_insensitively(sheet_name):
    data = build_workbook([_one_student()], sheet_name=sheet_name)
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.accepted is True


def test_missing_source_sheet_rejects_term():
    data = build_workbook([_one_student()], sheet_name="Results")
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.accepted is False
    assert any(i.category == "missing_sheet" for i in result.issues)


def test_non_xlsx_extension_rejected():
    result = parse_workbook(b"not really a workbook", filename="results.xls", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.accepted is False
    assert any(i.category == "file_type" for i in result.issues)


def test_corrupt_workbook_rejected_gracefully():
    result = parse_workbook(b"this is not a zip file at all", filename="results.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.accepted is False
    assert any(i.category == "unreadable_workbook" for i in result.issues)


def test_no_student_records_rejects_term():
    data = build_workbook([])
    result = parse_workbook(data, filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.accepted is False
    assert any(i.category == "no_students" for i in result.issues)


def test_fallback_layout_used_when_headers_unrecognisable():
    # Build a workbook with the *correct* fixed column widths but header text the classifier
    # cannot recognise at all (garbled row 1/2), forcing the documented fallback.
    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = "Source"
    ws.cell(row=1, column=1, value="SUBJECTS")
    ws.cell(row=2, column=1, value="NAMES")
    for start_letter, end_letter, _label in FALLBACK_SUBJECT_BLOCKS:
        start_col = column_index_from_string(start_letter)
        ws.cell(row=1, column=start_col, value="###")
        for offset in range(5):
            ws.cell(row=2, column=start_col + offset, value="???")
    for col_letter in FALLBACK_OTHERS_COLUMNS:
        ws.cell(row=2, column=column_index_from_string(col_letter), value="???")
    ws.cell(row=3, column=1, value="FALLBACK STUDENT")
    for start_letter, _end_letter, _label in FALLBACK_SUBJECT_BLOCKS:
        start_col = column_index_from_string(start_letter)
        for offset, value in enumerate(full_marks()):
            ws.cell(row=3, column=start_col + offset, value=value)
    ws.cell(row=3, column=column_index_from_string("BJ"), value=70)

    import io

    buffer = io.BytesIO()
    workbook.save(buffer)

    result = parse_workbook(buffer.getvalue(), filename="t1.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six")
    assert result.detection_method == "fallback"
    assert any(i.category == "fallback_layout" for i in result.issues)
    assert result.students_found == 1
    assert result.subjects_found == len(FALLBACK_SUBJECT_BLOCKS)


def test_canonical_subject_unrecognised_label_gets_generic_slug_not_hardcoded():
    code, display, group = canonical_subject("Robotics Club")
    assert code == "ROBOTICS_CLUB"
    assert group == "ROBOTICS_CLUB"
    assert display == "Robotics Club"


def test_canonical_subject_recognises_rme_variants():
    for label in ["R.M.E  (Religious & Moral Education)", "RME", "Religious and Moral Education"]:
        code, _display, group = canonical_subject(label)
        assert code == "RME"
        assert group == "RME"


class TestRealSampleWorkbooks:
    """Integration tests against the real workbooks. Skipped if sample_data/ is absent."""

    @pytest.fixture(autouse=True)
    def _skip_if_missing(self):
        if not SAMPLE_DATA_DIR.exists() or not any(SAMPLE_DATA_DIR.glob("*.xlsx")):
            pytest.skip("sample_data/ workbooks not present locally")

    def _parse(self, filename, term):
        path = SAMPLE_DATA_DIR / filename
        with open(path, "rb") as f:
            data = f.read()
        return parse_workbook(data, filename=filename, term=term, academic_year="2025/2026", class_name="Grade Six")

    def test_all_three_workbooks_have_source_and_are_accepted(self):
        for filename, term in [
            ("GRADE SIX FIRST TERM - Copy.xlsx", "First Term"),
            ("GRADE SIX SECOND TERM - Copy.xlsx", "Second Term"),
            ("GRADE SIX third TERM - Copy.xlsx", "Third Term"),
        ]:
            result = self._parse(filename, term)
            assert result.accepted is True, result.issues

    def test_expected_subject_blocks_detected(self):
        result = self._parse("GRADE SIX FIRST TERM - Copy.xlsx", "First Term")
        assert result.detection_method == "header"
        assert result.subjects_found == 12
        codes = {b.subject for b in result.subject_blocks}
        assert "GA" in codes and "TWI" in codes

    def test_third_term_unassessed_pupil_is_not_a_zero_performer(self):
        result = self._parse("GRADE SIX third TERM - Copy.xlsx", "Third Term")
        pupil_records = [r for r in result.records if r.student_name == "JEHU NKUNIM YIRENKYI"]
        assert pupil_records, "expected fixture student not found"
        assert all(r.assessment_status == "not_assessed" for r in pupil_records)
        assert all(r.final_score is None for r in pupil_records)

    def test_parser_does_not_depend_on_row_order(self):
        result_a = self._parse("GRADE SIX FIRST TERM - Copy.xlsx", "First Term")
        names_a = sorted(r.student_name for r in result_a.records if r.subject == "SCIENCE")

        # Re-parse a version of the same workbook with two student rows swapped.
        path = SAMPLE_DATA_DIR / "GRADE SIX FIRST TERM - Copy.xlsx"
        workbook = openpyxl.load_workbook(path)
        ws = workbook["Source "]
        row_a_values = [ws.cell(row=3, column=c).value for c in range(1, ws.max_column + 1)]
        row_b_values = [ws.cell(row=4, column=c).value for c in range(1, ws.max_column + 1)]
        for c, value in enumerate(row_b_values, start=1):
            ws.cell(row=3, column=c, value=value)
        for c, value in enumerate(row_a_values, start=1):
            ws.cell(row=4, column=c, value=value)

        import io

        buffer = io.BytesIO()
        workbook.save(buffer)
        swapped = parse_workbook(
            buffer.getvalue(), filename="swapped.xlsx", term="First Term", academic_year="2025/2026", class_name="Grade Six"
        )
        names_b = sorted(r.student_name for r in swapped.records if r.subject == "SCIENCE")
        assert names_a == names_b
