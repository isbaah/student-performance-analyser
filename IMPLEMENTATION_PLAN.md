# Implementation Plan — Student Performance Analyser

## 1. Workbook inspection findings

All three files were inspected directly with `openpyxl` (formulas preserved, `data_only=False`, plus a
`data_only=True` pass to see Excel's last-cached values for comparison only — never used as truth).

### 1.1 Worksheet names have trailing spaces

`wb.sheetnames` for all three files is:

```text
['Source ', 'Table for report ', 'Firstnames', 'Chart']
```

The worksheet the spec calls `Source` is actually named **`"Source "`** (trailing space). The parser must
match sheet names case-insensitively and **after `.strip()`**, not with an exact `"Source"` string. If no
sheet trims to `source`, that is a hard error ("missing Source worksheet").

### 1.2 Header layout (rows 1–2) matches the documented column plan, but must not be hardcoded

Row 1 contains one merged label per subject block (5 columns wide), e.g. `B1:F1 = "Literacy: ( Grammar,
Comprehension & Composition)"`, `AA1:AE1 = "Ghanaian lang. (Ga)"`, `AF1:AJ1 = "Ghanaian Lang, (Twi)"`
(note the comma typo instead of a period — canonical mapping must tolerate this), `AK1:AO1 = "R.M.E
(Religious & Moral Education)"` (double space), etc. Column `BJ1:BN1` is merged as `"OTHERS "`, and the
final block `BO1:BR1` is also merged (empty) — the "Others" super-header actually spans further than the
five real fields (Attendance/Conduct/Interest/Remarks/Total), Position lives outside that merge. This is a
template quirk, not something to special-case; the parser identifies `Attendance`, `Conduct/Attitude`,
`Interest`, `Class Teachers Remarks`, `Total`, `Position` directly from their row-2 text, independent of the
row-1 merge boundary.

Row 2 field headers repeat `TEST 1 100%`, `TEST 2 30%`, `GROUP WORK 20%`, `PROJECT WORK 20%`,
`EXAM SCORE (100%)` for every block, but Excel appended **invisible disambiguating digits** to make each
column-header unique for the workbook's named Table (`Table1`), e.g. `TEST 1 100%2`, `EXAM SCORE (100%)41`.
The parser must strip a trailing run of digits before matching a field header to its canonical field name.

**Because subjects may change in future workbooks (confirmed with the user), the parser must not hardcode
the twelve subject names as a fixed list.** Instead:

1. Scan row 1 for merged/labelled regions from column B up to (but excluding) the `OTHERS` header.
2. Group the columns under each label into consecutive 5-column blocks.
3. Within each block, read row 2 to identify which column is Test 1 / Test 2 / Group Work / Project Work /
   Exam by fuzzy-matching normalized header text (strip digits/punctuation, uppercase), not by fixed
   offset.
4. A canonical subject-name mapper (`config.py`/`parser.py`) turns the *observed* row-1 label into a
   stable `subject` key (e.g. `RME`, `GA`, `TWI`, `LITERACY`) using substring/keyword rules (`"GA"` vs
   `"TWI"` vs `"R.M.E"/"RME"` etc.), so punctuation/capitalisation drift across future terms does not
   create duplicate subjects. Any row-1 label that cannot be confidently canonicalised is kept as its own
   slugified subject with an `info`-level validation note ("unrecognised subject label — check spelling"),
   rather than silently dropped.
5. The exact known column ranges from the spec (B:F Literacy … BE:BI PE) are retained **only** as a
   documented fallback: if header-driven detection fails outright (e.g. row 1/2 missing or unreadable),
   the parser falls back to the fixed layout and raises a `warning` validation issue stating that fallback
   positions were used.

This keeps the system correct if a school adds/removes/reorders a subject next term.

### 1.3 Student data region

- Rows 1–2: headers (as above).
- Rows 3 onward: one student per row. All three workbooks currently have 14 students (rows 3–16).
- Row 17–19: fully blank (`None` in every inspected column).
- Row 20: a literal `"AVERAGE"` label in column A, with `SUBTOTAL(101, ...)` formulas in the score columns
  — this is a **summary row, not a student**, and must be excluded.
- Rows 21–28: free-text instructions merged across `A:D`, e.g. "INSTRUCTIONS FOR USE", explaining how staff
  should fill in the sheet. Also not student data.

Parsing rule: read forward from row 3; a row is a candidate student row only if column A (name) is
non-blank after stripping whitespace **and** the value is not a known non-student sentinel (`AVERAGE`,
`TOTAL`, `INSTRUCTIONS...`, etc., matched case-insensitively). Stop scanning at the first point where we
have seen at least one real student row and then hit either (a) a run of blank name cells followed by a
non-numeric/label row, or (b) the literal `AVERAGE` row. Continuing to scan a little past a single blank
row (rather than stopping at the very first blank) is necessary here, since rows 17–19 are blank *before*
the `AVERAGE` row — but scanning must never treat the instructions block as data. Concretely: stop the
student region permanently at the first row whose column-A value (case/space-insensitive) is `AVERAGE`, or
after a configurable number of consecutive fully-blank rows (default 3) with no further non-blank name seen
— whichever comes first.

### 1.4 Column BJ–BO ("Others" block)

Confirmed exact order: `BJ=Attendance`, `BK=Conduct/Attitude`, `BL=Interest`, `BM=Class Teacher's Remarks`,
`BN=Total` (workbook-computed, ignored), `BO=Position` (workbook-computed, ignored). Detected dynamically
from row-2 text (`"Attendance "`, `"Conduct / Attitude "`, `"Interest"`, `"Class Teachers Remarks"`,
`"Total "`, `"Position"`), with the same known-fallback-with-warning approach as the subject blocks.

### 1.5 Real data inconsistencies found (drove several spec rules)

- **Genuinely unassessed student**: Third Term, row 8, `JEHU NKUNIM YIRENKYI` — all 60 assessment cells
  (12 subjects × 5 fields) are blank. The workbook's own cached `Total` formula evaluates this to **0**,
  which would make the student look like a zero-scoring failure if we trusted the workbook total. This is
  the exact scenario Section 20 of the spec calls out: this student must be classified `not_assessed` for
  every subject and **excluded** from class/subject averages, not shown as a 0.
- **Ga/Twi are mutually exclusive per student, per the sample data**: every student has exactly one of Ga
  or Twi filled in and the other fully blank, in all three terms. No student has both filled in the sample
  files, so the "both assessed" warning path is exercised only by synthetic tests, not the real fixtures.
- **Near-duplicate names that must NOT auto-merge**: `FORDWUO OHENE YEBOAH` vs `FORDWUO OHENEBA YEBOAH`,
  and `SASRAKU OKO JEDIDHA` vs `SASRAKU AKUETTEH JEDIDIAH` — distinct students with high fuzzy-match
  similarity. These are used as regression tests to prove RapidFuzz suggestions never auto-merge.
  `ABDUL-RAZAK ZUL-QAR` (hyphenated) exercises name-normalisation of hyphens.
- **No attendance denominator in `Source`**: `BJ` holds a bare integer (e.g. 71, 57, 50). Cross-checking
  the (non-Source) `"Table for report "` sheet shows the report template renders this as
  `="Attendance: "&VLOOKUP(...)&"  Out Of: 71"` — **the "Out Of" value is a hardcoded literal string in the
  report template's formula**, not a real per-student or per-term data field, and it does not appear
  anywhere in `Source`. Consequently the app **cannot** safely compute a true attendance *percentage* from
  `Source` alone. Decision: expose the raw `BJ` value as `attendance` (a count, unit documented as
  "school's own attendance figure, denominator unknown"), and treat any "attendance percentage" metric as
  unavailable/not comparable unless a future workbook happens to supply a max-attendance figure — the
  Pattern Explorer's "Attendance versus Performance" preset shows a clear warning instead of a fabricated
  percentage.
- **Term 2 and Term 3 attendance values are byte-for-byte identical for every one of the 14 students.**
  This is precisely the "identical attendance values across uploaded terms" informational check the spec
  asks for (Section 8) — almost certainly a copy-forward artifact in the source data rather than a real
  coincidence, and the Data Quality tab must surface it as an `info` message telling the teacher to check
  whether Term 3 attendance was actually re-entered.
- Numbers in Row 1 headers and Row 2 headers carry inconsistent trailing whitespace throughout (`"SUBJECTS
  "`, `"NAMES "`, `"Total "`) — all header comparisons are done on trimmed/normalised text.
- Row order is identical across all three sample workbooks (same 14 names, same order), but the spec
  explicitly forbids relying on this, and matching is implemented purely by normalised name, never by row
  position.

## 2. Architecture

Follows the spec's recommended structure exactly (Section 5). Key module responsibilities:

- `config.py` — grade thresholds, status/trend thresholds, canonical subject keyword rules, known
  fallback column layout, app constants (max upload size, password env var name).
- `models.py` — typed dataclasses: `AssessmentRecord`, `ValidationIssue`, `SubjectBlock`, `ParsedTerm`.
- `parser.py` — workbook → `ParsedTerm` (long-format `AssessmentRecord` list + validation issues). Pure
  function of file bytes + filename + term label; no Streamlit imports; unit-testable in isolation.
- `scoring.py` — pure functions: `compute_ca_score`, `compute_final_score`, `grade_for_score`,
  `classify_completeness`. Single source of truth for the rounding rule.
- `validation.py` — additional cross-cutting validation not naturally produced while parsing a single row
  (duplicate names within a term, both Ga/Twi assessed, identical attendance across terms, unmatched names
  across terms).
- `matching.py` — name normalisation, exact-match keying, RapidFuzz suggestion generation (never merges).
- `analytics.py` — term/subject summaries, KPI computation, status/trend classification, scatter metric
  columns.
- `outliers.py` — MAD-preferred / IQR-fallback univariate flags + robust bivariate distance flag.
- `charts.py` — all Plotly figure builders (radar ×2, trend, grouped bar, distribution, heatmap, scatter
  presets).
- `insights.py` — deterministic per-student narrative bullets.
- `exports.py` — in-memory `.xlsx` (openpyxl writer) and CSV buffer builders.
- `ui_helpers.py` — small Streamlit-specific helpers (session-state accessors, cached wrappers, formatting).
- `app.py` — composition/rendering only; sidebar + 6 tabs.

State flow: uploaded file bytes → `parser.parse_workbook()` (cached via `st.cache_data` keyed on file bytes
hash + term label) → per-term `ParsedTerm` stored in `st.session_state` → on "Analyse Results", combine
selected terms → `matching` → long-format combined DataFrame → `analytics` derives summaries →
`outliers` derives flags → tabs render from session-state DataFrames, recomputing only chart-level
filters on rerun (heavy parse/match/analytics steps are cached or only rerun when inputs actually change).

## 3. Scoring rule reproduction

```python
ca_score = round((test_1 * 0.30 + test_2 + group_work + project_work) / 2, 0)
exam_component = exam_score / 2
final_score = ca_score + exam_component
```

The workbook's own formula (`=ROUND(SUM(B3*0.3,C3:E3)/2,0)+...+SUM(F3/2,...)`) confirms this exactly: CA is
rounded to a whole number *before* adding the halved exam score; the exam half is not separately rounded.
Excel's `ROUND` is round-half-away-from-zero, which differs from Python's banker's-rounding `round()` on
`.5` boundaries — `scoring.py` implements an explicit `excel_round()` helper instead of relying on builtin
`round()`, and this is the first thing covered by tests (e.g. `ROUND(2.5,0) == 3`, not 2).

## 4. Testing strategy

- Unit tests build small in-memory workbooks with `openpyxl.Workbook()` + `openpyxl.save_virtual_workbook`
  equivalent (write to `io.BytesIO`), covering: exact + shuffled header column order, missing subject
  block, fully blank subject, partially blank subject, out-of-range marks, non-numeric marks, blank
  trailing rows, an `AVERAGE`-style summary row, duplicate normalised names, both-Ga-and-Twi-assessed.
- Integration tests load the three real files from `sample_data/` directly, `pytest.importorskip`/
  `pytest.skip` if the folder is absent (keeps the suite green for anyone who clones the repo without the
  private fixtures), and assert exactly the real inconsistencies found above (row 8 Term 3 unassessed,
  Ga/Twi mutually exclusive, sheet found despite trailing space, row order independence by shuffling a
  parsed copy and re-matching).

## 5. Assumptions log (carried into README)

1. `Source` sheet-name matching is case/whitespace-insensitive.
2. Subject blocks are detected from row 1/2 headers; the twelve documented column ranges are a fallback
   only, used with a warning, not a hardcoded subject list.
3. A row is "not a student" if column A is blank, or equals (after trim/uppercase) `AVERAGE`/`TOTAL`, or if
   it falls inside the trailing instructions block. Student scanning stops at the first `AVERAGE` row or
   after 3 consecutive blank rows.
4. Ga and Twi are modelled as one `subject_group = "GHANAIAN_LANGUAGE"` with two possible `subject` values;
   a student assessed in only one contributes that one score to the term average; both blank is not a
   failure; both present keeps both scores and raises a warning.
5. Attendance has no reliable denominator in `Source`; it is surfaced as a raw figure, and any
   percentage-based attendance analysis is explicitly labelled as unavailable/uncertain rather than
   guessed.
6. Workbook `Total`/`Position` columns are read only for optional side-by-side display in Data Quality
   (to help a teacher sanity-check), never used in any calculation.
