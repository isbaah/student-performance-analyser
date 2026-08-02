from student_analyser.matching import build_student_keys
from student_analyser.parser import parse_workbook
from student_analyser.validation import (
    build_term_summary_cards,
    check_identical_attendance_across_terms,
    check_unmatched_names_across_terms,
)
from workbook_builder import build_workbook, full_marks


def _student(name, attendance):
    return {
        "name": name,
        "marks": {"Numeracy": full_marks()},
        "attendance": attendance,
        "conduct": "Good",
        "interest": "Sport",
        "remark": "Fine",
    }


def _parse(students, term, filename):
    data = build_workbook(students, subjects=["Numeracy"])
    return parse_workbook(data, filename=filename, term=term, academic_year="2025/2026", class_name="Grade Six")


def _match(parsed_terms):
    names_by_term = {pt.term: [r.student_name for r in pt.records if r.subject == "NUMERACY"] for pt in parsed_terms}
    return build_student_keys(names_by_term)


def test_identical_attendance_across_terms_flagged():
    students_a = [_student(f"STUDENT {i}", 60) for i in range(4)]
    students_b = [_student(f"STUDENT {i}", 60) for i in range(4)]
    term_a = _parse(students_a, "First Term", "t1.xlsx")
    term_b = _parse(students_b, "Second Term", "t2.xlsx")
    match_result = _match([term_a, term_b])

    issues = check_identical_attendance_across_terms([term_a, term_b], match_result)
    assert any(i.category == "attendance_comparability" for i in issues)


def test_different_attendance_across_terms_not_flagged():
    students_a = [_student(f"STUDENT {i}", 60 + i) for i in range(4)]
    students_b = [_student(f"STUDENT {i}", 70 + i) for i in range(4)]
    term_a = _parse(students_a, "First Term", "t1.xlsx")
    term_b = _parse(students_b, "Second Term", "t2.xlsx")
    match_result = _match([term_a, term_b])

    issues = check_identical_attendance_across_terms([term_a, term_b], match_result)
    assert not any(i.category == "attendance_comparability" for i in issues)


def test_too_few_common_students_not_flagged():
    students_a = [_student("ONLY STUDENT", 60)]
    students_b = [_student("ONLY STUDENT", 60)]
    term_a = _parse(students_a, "First Term", "t1.xlsx")
    term_b = _parse(students_b, "Second Term", "t2.xlsx")
    match_result = _match([term_a, term_b])

    issues = check_identical_attendance_across_terms([term_a, term_b], match_result)
    assert not any(i.category == "attendance_comparability" for i in issues)


def test_unmatched_name_across_terms_flagged():
    students_a = [_student("PRESENT BOTH", 60), _student("ONLY IN FIRST", 60)]
    students_b = [_student("PRESENT BOTH", 61)]
    term_a = _parse(students_a, "First Term", "t1.xlsx")
    term_b = _parse(students_b, "Second Term", "t2.xlsx")
    match_result = _match([term_a, term_b])

    issues = check_unmatched_names_across_terms([term_a, term_b], match_result)
    unmatched = [i for i in issues if i.category == "unmatched_name"]
    assert any(i.student_name == "ONLY IN FIRST" for i in unmatched)
    assert not any(i.student_name == "PRESENT BOTH" for i in unmatched)


def test_single_term_has_no_unmatched_name_check():
    students_a = [_student("SOLO STUDENT", 60)]
    term_a = _parse(students_a, "First Term", "t1.xlsx")
    match_result = _match([term_a])
    issues = check_unmatched_names_across_terms([term_a], match_result)
    assert issues == []


def test_term_summary_cards_reflect_accept_reject_status():
    accepted_term = _parse([_student("A", 60)], "First Term", "t1.xlsx")
    rejected_data = build_workbook([_student("A", 60)], subjects=["Numeracy"], sheet_name="NotSource")
    rejected_term = parse_workbook(
        rejected_data, filename="t2.xlsx", term="Second Term", academic_year="2025/2026", class_name="Grade Six"
    )

    cards = build_term_summary_cards([accepted_term, rejected_term])
    by_term = {c["term"]: c for c in cards}
    assert by_term["First Term"]["status"] == "Accepted"
    assert by_term["First Term"]["students_found"] == 1
    assert by_term["Second Term"]["status"] == "Rejected"
