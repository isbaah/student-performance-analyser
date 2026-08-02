"""Excel parsing (Section 6 of the spec).

Reads only the `Source` worksheet, detects subject blocks from the workbook's own row 1 /
row 2 headers wherever possible, and falls back to the documented fixed column layout (with
a warning) only if header-driven detection fails. Never trusts workbook Total/Position.
Never edits the uploaded workbook (it is opened read-only in memory and discarded).
"""

from __future__ import annotations

import io
import re

import openpyxl
from openpyxl.utils import column_index_from_string
from openpyxl.worksheet.worksheet import Worksheet

from student_analyser.config import (
    FALLBACK_OTHERS_COLUMNS,
    FALLBACK_SUBJECT_BLOCKS,
    FIELD_ORDER,
    FIELD_RANGES,
    GHANAIAN_LANGUAGE_GROUP,
    LARGE_WORKBOOK_ROW_WARNING_THRESHOLD,
    MAX_CONSECUTIVE_BLANK_ROWS,
    NON_STUDENT_ROW_LABELS,
    REQUIRED_SHEET_NAME,
)
from student_analyser.matching import normalize_name
from student_analyser.models import AssessmentRecord, ParsedTerm, SubjectBlock, ValidationIssue
from student_analyser.scoring import RawMarks, score_subject

_FIELD_DISPLAY = {
    "test_1": "Test 1",
    "test_2": "Test 2",
    "group_work": "Group Work",
    "project_work": "Project Work",
    "exam_score": "Examination",
    "attendance": "Attendance",
}


def _tokenize(text: str) -> list[str]:
    cleaned = re.sub(r"[^A-Za-z0-9]+", " ", text).upper()
    return cleaned.split()


def _clean_label(raw: str) -> str:
    return re.sub(r"\s+", " ", str(raw).strip())


def _clean_text(value) -> str | None:
    if value is None:
        return None
    text = re.sub(r"\s+", " ", str(value).strip())
    return text or None


def _classify_field(header_text: str) -> str | None:
    """Map a row-2 field header to one of FIELD_ORDER, ignoring Excel's uniqueness-suffix digits."""
    stripped = re.sub(r"\d+$", "", header_text.strip())
    tokens = _tokenize(stripped)
    if "TEST" in tokens and "1" in tokens:
        return "test_1"
    if "TEST" in tokens and "2" in tokens:
        return "test_2"
    if "GROUP" in tokens:
        return "group_work"
    if "PROJECT" in tokens:
        return "project_work"
    if "EXAM" in tokens or "EXAMINATION" in tokens:
        return "exam_score"
    return None


def _classify_other_field(header_text: str) -> str | None:
    tokens = _tokenize(header_text)
    if "ATTENDANCE" in tokens:
        return "attendance"
    if "CONDUCT" in tokens or "ATTITUDE" in tokens:
        return "conduct"
    if "INTEREST" in tokens:
        return "interest"
    if "REMARK" in tokens or "REMARKS" in tokens:
        return "teacher_remark"
    if "TOTAL" in tokens:
        return "workbook_total"
    if "POSITION" in tokens:
        return "workbook_position"
    return None


_COSMETIC_SUBJECT_ALIASES = {
    "LITERACY": "LITERACY",
    "NUMERACY": "NUMERACY",
    "SCIENCE": "SCIENCE",
    "FRENCH": "FRENCH",
    "HISTORY": "HISTORY",
    "COMPUTING": "COMPUTING",
    "PHYSICAL": "PE",
}


def canonical_subject(raw_label: str) -> tuple[str, str, str]:
    """Turn a workbook's own row-1 subject label into (code, display_name, subject_group).

    Only the Ga/Twi alternative-language grouping is a required domain rule. Every other
    subject is recognised via small cosmetic aliases when possible, and otherwise degrades
    gracefully to a slug derived directly from the workbook's own text -- so a school that
    changes its subject list next term does not require a code change here.
    """
    display = _clean_label(raw_label)
    tokens = _tokenize(raw_label)

    if "TWI" in tokens:
        return "TWI", display, GHANAIAN_LANGUAGE_GROUP
    if "GA" in tokens:
        return "GA", display, GHANAIAN_LANGUAGE_GROUP

    for token in tokens:
        if token in _COSMETIC_SUBJECT_ALIASES:
            code = _COSMETIC_SUBJECT_ALIASES[token]
            return code, display, code

    if "CREATIVE" in tokens:
        return "CREATIVE_ARTS", display, "CREATIVE_ARTS"
    if "CAREER" in tokens:
        return "CAREER_TECH", display, "CAREER_TECH"
    if {"RELIGIOUS", "MORAL"}.issubset(set(tokens)) or "RME" in tokens:
        return "RME", display, "RME"

    code = "_".join(tokens)[:40] if tokens else "SUBJECT"
    return code, display, code


def _try_header_detection(ws: Worksheet) -> tuple[list[SubjectBlock], dict[str, int], bool]:
    max_col = ws.max_column
    row1_entries: list[tuple[int, str]] = []
    for col in range(2, max_col + 1):
        value = ws.cell(row=1, column=col).value
        if value is not None and str(value).strip() != "":
            row1_entries.append((col, str(value).strip()))

    others_idx = None
    for i, (_col, text) in enumerate(row1_entries):
        if "OTHERS" in _tokenize(text):
            others_idx = i
            break
    if others_idx is None or others_idx == 0:
        return [], {}, False

    subject_entries = row1_entries[:others_idx]
    others_start_col = row1_entries[others_idx][0]

    blocks: list[SubjectBlock] = []
    for i, (start_col, label) in enumerate(subject_entries):
        end_col = subject_entries[i + 1][0] - 1 if i + 1 < len(subject_entries) else others_start_col - 1
        if end_col < start_col:
            return [], {}, False

        field_cols: dict[str, int] = {}
        duplicate = False
        for col in range(start_col, end_col + 1):
            header2 = ws.cell(row=2, column=col).value
            if header2 is None:
                continue
            field_name = _classify_field(str(header2))
            if field_name:
                if field_name in field_cols:
                    duplicate = True
                field_cols[field_name] = col

        if duplicate or not all(f in field_cols for f in FIELD_ORDER):
            return [], {}, False

        code, display, group = canonical_subject(label)
        blocks.append(
            SubjectBlock(
                subject=code,
                display_name=display,
                subject_group=group,
                columns=field_cols,
                detection_method="header",
            )
        )

    codes = [b.subject for b in blocks]
    if len(set(codes)) != len(codes):
        return [], {}, False

    others_field_cols: dict[str, int] = {}
    search_end = min(max_col, others_start_col + 12)
    for col in range(others_start_col, search_end + 1):
        header2 = ws.cell(row=2, column=col).value
        if header2 is None:
            continue
        field_name = _classify_other_field(str(header2))
        if field_name and field_name not in others_field_cols:
            others_field_cols[field_name] = col

    required_others = {"attendance", "conduct", "interest", "teacher_remark"}
    if not required_others.issubset(others_field_cols.keys()):
        return [], {}, False

    return blocks, others_field_cols, True


def _fallback_layout() -> tuple[list[SubjectBlock], dict[str, int]]:
    blocks: list[SubjectBlock] = []
    for start_letter, end_letter, label in FALLBACK_SUBJECT_BLOCKS:
        start_col = column_index_from_string(start_letter)
        end_col = column_index_from_string(end_letter)
        cols = list(range(start_col, end_col + 1))
        field_cols = {f: cols[i] for i, f in enumerate(FIELD_ORDER)}
        code, display, group = canonical_subject(label)
        blocks.append(
            SubjectBlock(
                subject=code,
                display_name=display,
                subject_group=group,
                columns=field_cols,
                detection_method="fallback",
            )
        )

    others_cols: dict[str, int] = {}
    for col_letter, field_key in FALLBACK_OTHERS_COLUMNS.items():
        if field_key in ("attendance", "conduct", "interest", "teacher_remark"):
            others_cols[field_key] = column_index_from_string(col_letter)
    return blocks, others_cols


def _detect_layout(
    ws: Worksheet, *, term: str, filename: str, worksheet: str
) -> tuple[list[SubjectBlock], dict[str, int], str, list[ValidationIssue]]:
    blocks, others_cols, ok = _try_header_detection(ws)
    if ok:
        return blocks, others_cols, "header", []

    issue = ValidationIssue(
        severity="warning",
        category="fallback_layout",
        term=term,
        filename=filename,
        worksheet=worksheet,
        message=(
            "Subject headers in rows 1-2 did not match the expected pattern, so the "
            "documented default column layout was used instead (Literacy B:F ... Physical "
            "Education BE:BI, Attendance/Conduct/Interest/Remarks BJ:BM). Please verify the "
            "workbook headers have not been altered."
        ),
    )
    blocks, others_cols = _fallback_layout()
    return blocks, others_cols, "fallback", [issue]


def _find_student_rows(ws: Worksheet) -> list[int]:
    rows: list[int] = []
    consecutive_blank = 0
    row = 3  # structural: row 1/2 are always headers, data begins row 3 (Section 2 of spec)
    max_row = ws.max_row
    while row <= max_row:
        raw_name = ws.cell(row=row, column=1).value
        name = "" if raw_name is None else re.sub(r"\s+", " ", str(raw_name).strip())
        if name == "":
            consecutive_blank += 1
            if consecutive_blank >= MAX_CONSECUTIVE_BLANK_ROWS:
                break
        else:
            if name.upper() in NON_STUDENT_ROW_LABELS:
                break
            consecutive_blank = 0
            rows.append(row)
        row += 1
    return rows


def _coerce_numeric(value, *, context: dict) -> tuple[float | None, ValidationIssue | None]:
    if value is None:
        return None, None
    if isinstance(value, bool):
        return None, ValidationIssue(
            severity="error",
            category="non_numeric",
            message="Unexpected true/false value found instead of a number.",
            **context,
        )
    if isinstance(value, (int, float)):
        return float(value), None
    if isinstance(value, str):
        stripped = value.strip()
        if stripped == "":
            return None, None
        try:
            return float(stripped), None
        except ValueError:
            field_label = _FIELD_DISPLAY.get(context.get("field"), context.get("field", "value"))
            return None, ValidationIssue(
                severity="error",
                category="non_numeric",
                message=f"{field_label} contains the non-numeric text '{value}'. Treated as missing -- check the source workbook.",
                **context,
            )
    field_label = _FIELD_DISPLAY.get(context.get("field"), context.get("field", "value"))
    return None, ValidationIssue(
        severity="error",
        category="non_numeric",
        message=f"{field_label} has an unexpected value type and was treated as missing.",
        **context,
    )


def _check_range(value: float, field: str, *, context: dict) -> ValidationIssue | None:
    lo, hi = FIELD_RANGES[field]
    if lo <= value <= hi:
        return None
    field_label = _FIELD_DISPLAY.get(field, field)
    return ValidationIssue(
        severity="error",
        category="out_of_range",
        message=f"{field_label} of {value:g} is outside the expected {lo:g}-{hi:g} range. Check the source workbook.",
        **context,
    )


def parse_workbook(
    file_bytes: bytes,
    *,
    filename: str,
    term: str,
    academic_year: str,
    class_name: str,
) -> ParsedTerm:
    """Parse one uploaded workbook into a clean long-format ParsedTerm.

    Returns structured validation issues rather than raising, except for genuinely
    unreadable input where an `error`-severity issue is attached and `accepted=False`.
    """
    issues: list[ValidationIssue] = []

    if not filename.lower().endswith(".xlsx"):
        issues.append(
            ValidationIssue(
                severity="error",
                category="file_type",
                term=term,
                filename=filename,
                message="Only .xlsx files are supported. Please save the workbook as .xlsx and re-upload.",
            )
        )
        return ParsedTerm(term=term, filename=filename, accepted=False, issues=issues)

    try:
        workbook = openpyxl.load_workbook(io.BytesIO(file_bytes), data_only=False, read_only=False, keep_links=False)
    except Exception as exc:  # noqa: BLE001 - any failure here must become a structured issue, not a crash
        issues.append(
            ValidationIssue(
                severity="error",
                category="unreadable_workbook",
                term=term,
                filename=filename,
                message=f"The workbook could not be opened. It may be corrupt or not a valid Excel file ({exc}).",
            )
        )
        return ParsedTerm(term=term, filename=filename, accepted=False, issues=issues)

    sheet_name = next((n for n in workbook.sheetnames if n.strip().lower() == REQUIRED_SHEET_NAME), None)
    if sheet_name is None:
        issues.append(
            ValidationIssue(
                severity="error",
                category="missing_sheet",
                term=term,
                filename=filename,
                message="No worksheet named 'Source' was found. Check that the workbook has not been renamed or restructured.",
            )
        )
        return ParsedTerm(term=term, filename=filename, accepted=False, issues=issues)

    ws = workbook[sheet_name]

    blocks, others_cols, detection_method, detect_issues = _detect_layout(
        ws, term=term, filename=filename, worksheet=sheet_name
    )
    issues.extend(detect_issues)
    if not blocks:
        issues.append(
            ValidationIssue(
                severity="error",
                category="layout_detection_failed",
                term=term,
                filename=filename,
                worksheet=sheet_name,
                message="No subject blocks could be identified, even using the documented fallback layout.",
            )
        )
        return ParsedTerm(term=term, filename=filename, accepted=False, issues=issues, detection_method=detection_method)

    student_rows = _find_student_rows(ws)
    if not student_rows:
        issues.append(
            ValidationIssue(
                severity="error",
                category="no_students",
                term=term,
                filename=filename,
                worksheet=sheet_name,
                message="No student records were found below the header rows.",
            )
        )
        return ParsedTerm(term=term, filename=filename, accepted=False, issues=issues, detection_method=detection_method)

    if len(student_rows) > LARGE_WORKBOOK_ROW_WARNING_THRESHOLD:
        issues.append(
            ValidationIssue(
                severity="info",
                category="large_workbook",
                term=term,
                filename=filename,
                worksheet=sheet_name,
                message=f"This workbook has an unusually large number of student rows ({len(student_rows)}); processing may take longer than usual.",
            )
        )

    records: list[AssessmentRecord] = []
    valid_assessment_count = 0
    seen_normalized_names: dict[str, list[int]] = {}

    for row in student_rows:
        raw_name = ws.cell(row=row, column=1).value
        student_name = re.sub(r"\s+", " ", str(raw_name).strip())
        normalized_name = normalize_name(student_name)
        seen_normalized_names.setdefault(normalized_name, []).append(row)

        base_context = dict(term=term, filename=filename, worksheet=sheet_name, row=row, student_name=student_name)

        attendance_raw = ws.cell(row=row, column=others_cols["attendance"]).value
        attendance_val, att_issue = _coerce_numeric(attendance_raw, context={**base_context, "field": "attendance"})
        if att_issue:
            issues.append(att_issue)
        conduct_val = _clean_text(ws.cell(row=row, column=others_cols["conduct"]).value)
        interest_val = _clean_text(ws.cell(row=row, column=others_cols["interest"]).value)
        remark_val = _clean_text(ws.cell(row=row, column=others_cols["teacher_remark"]).value)

        subject_status: dict[str, str] = {}

        for block in blocks:
            raw_values = {}
            for field in FIELD_ORDER:
                cell_value = ws.cell(row=row, column=block.columns[field]).value
                value, issue = _coerce_numeric(
                    cell_value, context={**base_context, "subject": block.display_name, "field": field}
                )
                if issue:
                    issues.append(issue)
                if value is not None:
                    range_issue = _check_range(
                        value, field, context={**base_context, "subject": block.display_name, "field": field}
                    )
                    if range_issue:
                        issues.append(range_issue)
                raw_values[field] = value

            marks = RawMarks(**raw_values)
            scored = score_subject(marks)
            subject_status[block.subject] = scored.assessment_status

            if scored.assessment_status == "incomplete":
                issues.append(
                    ValidationIssue(
                        severity="warning",
                        category="incomplete_subject",
                        term=term,
                        filename=filename,
                        worksheet=sheet_name,
                        row=row,
                        student_name=student_name,
                        subject=block.display_name,
                        message=(
                            f"{student_name}'s {block.display_name} record has some but not all of "
                            "Test 1/Test 2/Group Work/Project Work/Examination filled in. The final "
                            "score was left blank rather than assumed zero -- check the source workbook."
                        ),
                    )
                )
            elif scored.assessment_status == "assessed":
                valid_assessment_count += 1

            records.append(
                AssessmentRecord(
                    academic_year=academic_year,
                    class_name=class_name,
                    term=term,
                    student_id_internal=f"{filename}#{row}",
                    student_name=student_name,
                    student_name_normalized=normalized_name,
                    subject=block.subject,
                    subject_group=block.subject_group,
                    assessment_status=scored.assessment_status,
                    test_1=marks.test_1,
                    test_2=marks.test_2,
                    group_work=marks.group_work,
                    project_work=marks.project_work,
                    exam_score=marks.exam_score,
                    ca_score=scored.ca_score,
                    exam_component=scored.exam_component,
                    final_score=scored.final_score,
                    grade=scored.grade,
                    grade_description=scored.grade_description,
                    attendance=attendance_val,
                    conduct=conduct_val,
                    interest=interest_val,
                    teacher_remark=remark_val,
                    source_filename=filename,
                    source_row=row,
                )
            )

        if subject_status.get("GA") == "assessed" and subject_status.get("TWI") == "assessed":
            issues.append(
                ValidationIssue(
                    severity="warning",
                    category="both_ga_twi",
                    term=term,
                    filename=filename,
                    worksheet=sheet_name,
                    row=row,
                    student_name=student_name,
                    message=(
                        f"{student_name} has marks recorded for both Ga and Twi this term. These are "
                        "meant to be alternative language choices -- both scores are kept, but please "
                        "confirm which language the student actually takes."
                    ),
                )
            )

        if subject_status and all(status == "not_assessed" for status in subject_status.values()):
            issues.append(
                ValidationIssue(
                    severity="warning",
                    category="unassessed_student",
                    term=term,
                    filename=filename,
                    worksheet=sheet_name,
                    row=row,
                    student_name=student_name,
                    message=(
                        f"{student_name} has no assessed subjects this term. Excluded from class and "
                        "subject averages rather than counted as a zero performer."
                    ),
                )
            )

    for normalized_name, rows in seen_normalized_names.items():
        if len(rows) > 1:
            issues.append(
                ValidationIssue(
                    severity="error",
                    category="duplicate_name",
                    term=term,
                    filename=filename,
                    worksheet=sheet_name,
                    message=(
                        f"The name '{normalized_name}' appears {len(rows)} times in this term "
                        f"(rows {', '.join(str(r) for r in rows)}). Check for accidental duplicate entries."
                    ),
                )
            )

    return ParsedTerm(
        term=term,
        filename=filename,
        accepted=True,
        records=records,
        issues=issues,
        subject_blocks=blocks,
        students_found=len(student_rows),
        subjects_found=len(blocks),
        valid_assessment_records=valid_assessment_count,
        detection_method=detection_method,
    )
