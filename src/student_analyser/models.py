"""Typed structures shared across the parsing/scoring/analytics pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

Severity = Literal["error", "warning", "info"]
AssessmentStatus = Literal["assessed", "incomplete", "not_assessed"]


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """A single, structured, teacher-friendly validation message."""

    severity: Severity
    message: str
    category: str = "general"
    term: str | None = None
    filename: str | None = None
    worksheet: str | None = None
    row: int | None = None
    student_name: str | None = None
    subject: str | None = None
    field: str | None = None

    def as_dict(self) -> dict:
        return {
            "severity": self.severity,
            "category": self.category,
            "term": self.term,
            "filename": self.filename,
            "worksheet": self.worksheet,
            "row": self.row,
            "student_name": self.student_name,
            "subject": self.subject,
            "field": self.field,
            "message": self.message,
        }


@dataclass(frozen=True, slots=True)
class SubjectBlock:
    """A detected (or fallback) five-field subject block within the Source sheet."""

    subject: str  # canonical code, e.g. "SCIENCE", "GA", "TWI"
    display_name: str  # cleaned label as it appeared in the workbook
    subject_group: str  # equals `subject` unless part of an alternatives group (Ga/Twi)
    columns: dict[str, int]  # field name -> 1-based column index, keys = FIELD_ORDER
    detection_method: Literal["header", "fallback"]


@dataclass(frozen=True, slots=True)
class AssessmentRecord:
    """One row of the clean long-format assessment table (Section 6 of the spec)."""

    academic_year: str
    class_name: str
    term: str
    student_id_internal: str
    student_name: str
    student_name_normalized: str
    subject: str
    subject_group: str
    assessment_status: AssessmentStatus
    test_1: float | None
    test_2: float | None
    group_work: float | None
    project_work: float | None
    exam_score: float | None
    ca_score: float | None
    exam_component: float | None
    final_score: float | None
    grade: str | None
    grade_description: str | None
    attendance: float | None
    conduct: str | None
    interest: str | None
    teacher_remark: str | None
    source_filename: str
    source_row: int


@dataclass(slots=True)
class ParsedTerm:
    """Result of parsing one uploaded workbook."""

    term: str
    filename: str
    accepted: bool
    records: list[AssessmentRecord] = field(default_factory=list)
    issues: list[ValidationIssue] = field(default_factory=list)
    subject_blocks: list[SubjectBlock] = field(default_factory=list)
    students_found: int = 0
    subjects_found: int = 0
    valid_assessment_records: int = 0
    detection_method: Literal["header", "fallback", "none"] = "none"

    @property
    def errors(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "error"]

    @property
    def warnings(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "warning"]

    @property
    def infos(self) -> list[ValidationIssue]:
        return [i for i in self.issues if i.severity == "info"]
