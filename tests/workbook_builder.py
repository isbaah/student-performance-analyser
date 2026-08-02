"""Builds small in-memory .xlsx workbooks that mimic the real Source layout, for tests."""

from __future__ import annotations

import io

import openpyxl

FIELD_HEADERS = ["TEST 1 100%", "TEST 2 30%", "GROUP WORK 20%", "PROJECT WORK 20%", "EXAM SCORE (100%)"]

DEFAULT_SUBJECTS = [
    "Literacy: (Grammar, Comprehension and Composition)",
    "Numeracy",
    "Science",
    "French",
    "History",
    "Ghanaian lang. (Ga)",
    "Ghanaian Lang, (Twi)",
    "R.M.E  (Religious & Moral Education)",
    "Computing",
    "Creative Arts",
    "Career Technology",
    "Physical Education",
]

OTHER_HEADERS = ["Attendance", "Conduct / Attitude", "Interest", "Class Teachers Remarks", "Total", "Position"]


def build_workbook(
    students: list[dict],
    *,
    subjects: list[str] | None = None,
    sheet_name: str = "Source",
    other_sheet_names: list[str] | None = None,
    trailing_rows: list[list] | None = None,
    suffix_digits: bool = True,
) -> bytes:
    """Build a workbook matching the real Source layout.

    `students` is a list of dicts: {"name", "marks": {subject: [t1,t2,g,p,e]}, "attendance",
    "conduct", "interest", "remark"}. A mark in the per-subject list may be None to simulate a
    blank cell, or a non-numeric string to simulate a data-entry error.
    """
    subjects = DEFAULT_SUBJECTS if subjects is None else subjects
    workbook = openpyxl.Workbook()
    ws = workbook.active
    ws.title = sheet_name

    ws.cell(row=1, column=1, value="SUBJECTS")
    ws.cell(row=2, column=1, value="NAMES")

    subject_start_col: dict[str, int] = {}
    col = 2
    suffix_counter = 2
    for block_index, subject in enumerate(subjects):
        subject_start_col[subject] = col
        ws.cell(row=1, column=col, value=subject)
        for offset, header in enumerate(FIELD_HEADERS):
            text = header
            if suffix_digits and block_index > 0:
                text = f"{header}{suffix_counter}"
                suffix_counter += 1
            ws.cell(row=2, column=col + offset, value=text)
        col += 5

    others_col = col
    ws.cell(row=1, column=others_col, value="OTHERS")
    for offset, header in enumerate(OTHER_HEADERS):
        ws.cell(row=2, column=others_col + offset, value=header)

    row = 3
    for student in students:
        ws.cell(row=row, column=1, value=student["name"])
        marks = student.get("marks", {})
        for subject in subjects:
            start_col = subject_start_col[subject]
            values = marks.get(subject, [None, None, None, None, None])
            for offset, value in enumerate(values):
                ws.cell(row=row, column=start_col + offset, value=value)
        ws.cell(row=row, column=others_col, value=student.get("attendance"))
        ws.cell(row=row, column=others_col + 1, value=student.get("conduct"))
        ws.cell(row=row, column=others_col + 2, value=student.get("interest"))
        ws.cell(row=row, column=others_col + 3, value=student.get("remark"))
        row += 1

    for extra_row in trailing_rows or []:
        for c, value in enumerate(extra_row, start=1):
            ws.cell(row=row, column=c, value=value)
        row += 1

    for extra_name in other_sheet_names or []:
        workbook.create_sheet(extra_name)

    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def full_marks(test_1=80, test_2=25, group_work=18, project_work=19, exam_score=70):
    return [test_1, test_2, group_work, project_work, exam_score]
