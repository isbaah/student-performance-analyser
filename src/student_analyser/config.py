"""Central configuration: thresholds, constants, and the known-layout fallback.

Nothing in this module hardcodes an assumption that a school always teaches the same
twelve subjects. The parser (`parser.py`) detects subject blocks from the workbook's own
row 1 / row 2 headers at runtime; the constants below are only:

- grading / status / trend thresholds (fixed business rules from the spec), and
- a *documented fallback* column layout, used only if header-driven detection fails.
"""

from __future__ import annotations

TERM_LABELS: tuple[str, ...] = ("First Term", "Second Term", "Third Term")

REQUIRED_SHEET_NAME = "source"  # matched case/whitespace-insensitively

MAX_UPLOAD_SIZE_MB = 15
LARGE_WORKBOOK_ROW_WARNING_THRESHOLD = 500  # student rows above this raise an "info" flag

APP_PASSWORD_ENV_VAR = "APP_PASSWORD"

# --- Score field order within a five-column subject block --------------------------------
FIELD_ORDER: tuple[str, ...] = (
    "test_1",
    "test_2",
    "group_work",
    "project_work",
    "exam_score",
)

FIELD_RANGES: dict[str, tuple[float, float]] = {
    "test_1": (0, 100),
    "test_2": (0, 30),
    "group_work": (0, 20),
    "project_work": (0, 20),
    "exam_score": (0, 100),
}

# --- Grade thresholds (Section 7) ---------------------------------------------------------
# Ordered highest-first; first threshold the final score meets/exceeds wins.
GRADE_THRESHOLDS: tuple[tuple[float, str, str], ...] = (
    (84.5, "A+", "Excellent"),
    (79.5, "A", "Very Good"),
    (74.5, "B+", "Good"),
    (69.5, "B", "High Average"),
    (64.5, "C+", "Average"),
    (59.5, "C", "Low Average"),
    (54.5, "D", "Pass"),
    (49.5, "E", "Weak Pass"),
)
DEFAULT_GRADE = ("F", "Low")

# --- Student status thresholds (Section 15) -----------------------------------------------
PASS_MARK = 49.5
URGENT_SUPPORT_SUBJECT_COUNT = 4
MONITOR_SUBJECT_COUNT_RANGE = (2, 3)
STRONG_AVERAGE_THRESHOLD = 75.0
MONITOR_AVERAGE_RANGE = (50.0, 59.49)

# --- Cross-term trend thresholds ----------------------------------------------------------
IMPROVING_DELTA = 5.0
DECLINING_DELTA = -5.0

# --- Deterministic student insights (Section 14) -------------------------------------------
# Fixed, documented, teacher-friendly thresholds -- distinct from the statistical/robust
# outlier flags in outliers.py, which adapt to each class's own score distribution.
STRONGEST_SUBJECTS_COUNT = 3
SUPPORT_SUBJECTS_COUNT = 3
VS_CLASS_AVERAGE_GAP_THRESHOLD = 10.0
CA_EXAM_GAP_INSIGHT_THRESHOLD = 15.0
UNEVEN_PROFILE_STD_THRESHOLD = 20.0
PERSISTENT_LOW_SCORE_MIN_TERMS = 2
ATTENDANCE_CONCERN_THRESHOLD_PCT = 80.0

# --- Outlier detection ----------------------------------------------------------------------
MAD_MIN_SAMPLE_SIZE = 8  # below this, prefer IQR (MAD scale estimate is unstable)
MAD_CONSTANT = 1.4826  # scales MAD to be comparable to a standard deviation under normality
ROBUST_Z_FLAG_THRESHOLD = 3.5  # commonly used modified z-score threshold (Iglewicz & Hoaglin)
IQR_MULTIPLIER = 1.5

# --- Non-student sentinel rows in column A (Section 3 of IMPLEMENTATION_PLAN.md) -----------
NON_STUDENT_ROW_LABELS = {
    "AVERAGE",
    "AVERAGES",
    "TOTAL",
    "TOTALS",
    "INSTRUCTIONS FOR USE",
    "NOTE",
    "NOTES",
}
MAX_CONSECUTIVE_BLANK_ROWS = 3

# --- Canonical subject aliasing --------------------------------------------------------------
# Only Ga/Twi grouping is a required domain rule (spec: "treat Ga and Twi as alternative
# language subjects"). Everything else falls back to generic slugification of whatever
# label the workbook actually contains, so a school changing its subject list next term
# does not require a code change.
GHANAIAN_LANGUAGE_GROUP = "GHANAIAN_LANGUAGE"

# --- Known column layout: fallback only, used with a warning if header detection fails -----
# (column_letter_start, column_letter_end, fallback_subject_label)
FALLBACK_SUBJECT_BLOCKS: tuple[tuple[str, str, str], ...] = (
    ("B", "F", "Literacy: (Grammar, Comprehension and Composition)"),
    ("G", "K", "Numeracy"),
    ("L", "P", "Science"),
    ("Q", "U", "French"),
    ("V", "Z", "History"),
    ("AA", "AE", "Ghanaian Language: Ga"),
    ("AF", "AJ", "Ghanaian Language: Twi"),
    ("AK", "AO", "Religious and Moral Education"),
    ("AP", "AT", "Computing"),
    ("AU", "AY", "Creative Arts"),
    ("AZ", "BD", "Career Technology"),
    ("BE", "BI", "Physical Education"),
)
FALLBACK_OTHERS_COLUMNS: dict[str, str] = {
    "BJ": "attendance",
    "BK": "conduct",
    "BL": "interest",
    "BM": "teacher_remark",
    "BN": "workbook_total",
    "BO": "workbook_position",
}
FALLBACK_NAME_COLUMN = "A"
FALLBACK_HEADER_ROW_1 = 1
FALLBACK_HEADER_ROW_2 = 2
FALLBACK_DATA_START_ROW = 3
