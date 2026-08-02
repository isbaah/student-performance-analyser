# Claude Code Build Specification: Student Performance Analyser

You are a senior Python engineer, data-product designer, and education analytics developer. Build a small, dependable web application that allows a teacher to upload first-, second-, and third-term Excel result workbooks, combines the terms, and provides clear class-level and individual-student performance analysis.

The application must be simple enough for a non-technical teacher to use without training. It must prioritise correct calculations, understandable visualisations, privacy, and easy deployment over architectural complexity.

## 1. Product objective

Build a stateless MVP named **Student Performance Analyser**.

The main workflow is:

1. A teacher enters an academic year and class name.
2. The teacher uploads one, two, or three Excel workbooks.
3. The system validates each workbook and reads only the `Source` worksheet.
4. The system transforms the wide source table into a clean long-format dataset.
5. The system recalculates subject results from the raw assessment marks.
6. The system matches students across terms without relying on row order.
7. The system displays class, subject, pattern/outlier, and individual-student dashboards.
8. The teacher can download cleaned data and summary tables.

Do not build a school-management system. This MVP has no database, student account, parent portal, fees module, chatbot, generative AI, or permanent student storage.

## 2. Sample workbooks

Before writing production code, inspect these three real workbooks in `sample_data/`:

- `GRADE SIX FIRST TERM - Copy.xlsx`
- `GRADE SIX SECOND TERM - Copy.xlsx`
- `GRADE SIX third TERM - Copy.xlsx`

Do not hardcode student names or class size.

The files contain four worksheets, but the application must read only the worksheet named `Source`.

The known `Source` layout is:

- Row 1: subject headings, with each subject spanning five columns
- Row 2: assessment field headings
- Row 3 onward: student records
- Column A: student name
- Columns B:BI: twelve five-column subject blocks
- Column BJ: attendance
- Column BK: conduct/attitude
- Column BL: interest
- Column BM: class teacher's remarks
- Column BN: workbook total
- Column BO: workbook position

The twelve known subject blocks are:

1. Literacy: Grammar, Comprehension and Composition — B:F
2. Numeracy — G:K
3. Science — L:P
4. French — Q:U
5. History — V:Z
6. Ghanaian Language: Ga — AA:AE
7. Ghanaian Language: Twi — AF:AJ
8. Religious and Moral Education — AK:AO
9. Computing — AP:AT
10. Creative Arts — AU:AY
11. Career Technology — AZ:BD
12. Physical Education — BE:BI

Each subject block contains:

1. Test 1, entered over 100
2. Test 2, entered over 30
3. Group Work, entered over 20
4. Project Work, entered over 20
5. Examination, entered over 100

The parser should derive subject blocks from rows 1 and 2 where possible. The known positions may be used only as a documented fallback with a warning.

## 3. Required technology

Use this deliberately small stack:

- Python 3.11+
- Streamlit for the web application
- Pandas for transformation and analytics
- OpenPyXL for reading and writing `.xlsx` files
- Plotly Express and Plotly Graph Objects for interactive visualisations
- Pydantic or typed dataclasses for structured validation results
- RapidFuzz for conservative name-match suggestions
- Pytest for automated tests

Do not introduce Django, Flask, FastAPI, React, Redis, Celery, background workers, microservices, or an external API.

A small optional Dockerfile may be included for Render deployment, but Docker must not be required for local development.

## 4. Hosting target

Design the project for two easy deployment options:

### Primary: Streamlit Community Cloud

The repository should be deployable directly from GitHub with:

- entry point: `app.py`
- dependency file: `requirements.txt`
- optional configuration: `.streamlit/config.toml`
- secrets documented through `.streamlit/secrets.toml.example`

### Alternative: Render

Also include:

- `render.yaml`
- start command using the platform `PORT`, for example:

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port $PORT
```

Do not make the application depend on either provider-specific service.

## 5. Recommended project structure

```text
student-performance-analyser/
├── app.py
├── pyproject.toml
├── requirements.txt
├── README.md
├── IMPLEMENTATION_PLAN.md
├── render.yaml
├── Dockerfile
├── .gitignore
├── .streamlit/
│   ├── config.toml
│   └── secrets.toml.example
├── sample_data/
│   └── .gitkeep
├── src/
│   └── student_analyser/
│       ├── __init__.py
│       ├── config.py
│       ├── models.py
│       ├── parser.py
│       ├── scoring.py
│       ├── validation.py
│       ├── matching.py
│       ├── analytics.py
│       ├── outliers.py
│       ├── charts.py
│       ├── insights.py
│       ├── exports.py
│       └── ui_helpers.py
└── tests/
    ├── test_parser.py
    ├── test_scoring.py
    ├── test_validation.py
    ├── test_matching.py
    ├── test_analytics.py
    ├── test_outliers.py
    └── test_exports.py
```

Keep `app.py` focused on composition and page rendering. Put parsing, calculations, analytics, outlier detection, chart generation, and exports in separate modules.

## 6. Excel parsing requirements

Implement a parser that:

- accepts only `.xlsx` files;
- verifies that `Source` exists;
- opens workbooks without evaluating macros or executing external content;
- ignores cached workbook totals, ranks, and formula results as authoritative values;
- detects subject blocks from rows 1 and 2;
- stops after the student data region;
- ignores fully blank trailing rows;
- trims whitespace from names and text fields;
- preserves the original displayed student name;
- creates a normalised name for matching;
- treats blank assessment cells as missing, not zero;
- returns structured validation issues rather than unhandled exceptions;
- never edits the uploaded workbook.

Create a canonical subject mapping so variations such as `R.M.E`, `RME`, `Ghanaian Lang. (Ga)`, and punctuation/capitalisation differences map consistently.

The clean long-format assessment table should include at least:

```text
academic_year
class_name
term
student_id_internal
student_name
student_name_normalized
subject
subject_group
assessment_status
test_1
test_2
group_work
project_work
exam_score
ca_score
exam_component
final_score
grade
grade_description
attendance
conduct
interest
teacher_remark
source_filename
source_row
```

`subject_group` must identify Ga and Twi as alternative Ghanaian-language subjects.

## 7. Exact scoring rules

Recalculate scores from the raw marks. Never trust the workbook's Total or Position as the source of truth.

For every complete subject record:

```python
ca_score = round((test_1 * 0.30 + test_2 + group_work + project_work) / 2, 0)
exam_component = exam_score / 2
final_score = ca_score + exam_component
```

Confirm and reproduce the intended Excel rounding behaviour using explicit tests, especially values ending in `.5`.

Grade thresholds:

| Final score | Grade | Description |
|---|---|---|
| `>= 84.5` | A+ | Excellent |
| `>= 79.5` | A | Very Good |
| `>= 74.5` | B+ | Good |
| `>= 69.5` | B | High Average |
| `>= 64.5` | C+ | Average |
| `>= 59.5` | C | Low Average |
| `>= 54.5` | D | Pass |
| `>= 49.5` | E | Weak Pass |
| `< 49.5` | F | Low |

If all five fields for a subject are blank:

- classify it as `not_assessed`;
- leave calculated scores null;
- exclude it from averages.

If some but not all five fields are blank:

- classify it as `incomplete`;
- leave the final score null by default;
- display a warning;
- do not silently fill missing values with zero.

A student's term average is the mean of valid assessed subject final scores.

Ga and Twi are alternatives. A blank alternative language must not count as failure. If both contain marks, keep both but issue a warning.

## 8. Validation rules

Return validation issues containing:

- severity: `error`, `warning`, or `info`;
- term;
- filename;
- worksheet;
- row;
- student name when known;
- subject when known;
- field;
- clear teacher-friendly message.

Check for:

- missing `Source` sheet;
- unreadable/corrupt workbook;
- no student records;
- duplicate normalised names within one term;
- Test 1 outside 0–100;
- Test 2 outside 0–30;
- Group Work outside 0–20;
- Project Work outside 0–20;
- Examination outside 0–100;
- non-numeric values in numeric cells;
- partial subject assessments;
- a student with no assessed subjects;
- both Ga and Twi assessed;
- unexpected subject layout;
- unusually large workbook;
- identical attendance values across uploaded terms as an informational check;
- names not matched across terms.

Errors that make a term unusable should reject only that term. Valid uploaded terms should still be analysable.

## 9. Student matching across terms

Normalise names by:

- uppercasing;
- trimming outer whitespace;
- collapsing repeated spaces;
- standardising hyphens and apostrophes;
- removing harmless punctuation;
- preserving name-token order.

Match exact normalised names first.

For unresolved names, use RapidFuzz only to generate conservative suggestions. Never automatically merge uncertain matches. Show the similarity score in Data Quality and leave unconfirmed names separate.

Generate a stable internal student key for matched records within the current session.

## 10. Streamlit application layout

Use a clean wide layout:

```python
st.set_page_config(
    page_title="Student Performance Analyser",
    page_icon="📊",
    layout="wide",
)
```

Avoid an AI-chat appearance, excessive gradients, animation, glass effects, and decorative clutter. Use restrained CSS only where Streamlit defaults need improvement.

### Sidebar

Place these controls in the sidebar:

- academic year;
- class name;
- First Term `.xlsx` uploader;
- Second Term `.xlsx` uploader;
- Third Term `.xlsx` uploader;
- `Analyse Results` button;
- `Clear Session` button;
- visible privacy notice.

Allow analysis with one, two, or three valid files.

Use `st.session_state` for all current analysis state. Do not use global mutable data shared by users.

### Main tabs

Create:

1. **Class Overview**
2. **Pattern Explorer**
3. **Subject Analysis**
4. **Student Drill-down**
5. **Data Quality**
6. **Downloads**

Before analysis, show a short explanation and upload instructions rather than empty charts.

## 11. Class Overview

Provide a term selector:

- All Available Terms
- First Term
- Second Term
- Third Term

For one selected term, show KPI cards for:

- assessed students;
- class average;
- median score;
- pass rate (`term average >= 49.5`);
- students needing support;
- strongest subject.

For all terms, show:

- matched students;
- latest class average;
- average change from earliest to latest term;
- number improving;
- number declining;
- subject with greatest improvement.

Include:

- class average trend by term;
- grouped subject averages by term;
- grade distribution;
- student performance table;
- student-by-subject heatmap;
- class radar/spider chart.

### Class radar/spider chart

Use Plotly `go.Scatterpolar`.

Requirements:

- one axis per assessed subject;
- radial range fixed to 0–100;
- selected-term subject averages as the main polygon;
- when `All Available Terms` is selected, optionally overlay one polygon per term;
- do not combine Ga and Twi into one misleading average;
- show assessed pupil count in hover text for each subject;
- allow the teacher to hide/show traces through the legend;
- keep labels readable even with eleven or twelve subject axes.

The radar chart must support pattern recognition, not ranking. Keep the ranked subject table available beside or below it.

## 12. Pattern Explorer

This tab is specifically for identifying clusters, relationships, unusual students, and possible intervention groups.

Create an interactive scatter-plot explorer where each dot represents one student.

### Controls

Provide:

- term selector;
- X-axis metric selector;
- Y-axis metric selector;
- optional colour grouping;
- minimum assessed-subject filter;
- option to display student labels;
- option to show class median/reference lines;
- option to show robust outlier flags.

Supported metrics should include, where data exists:

- overall term average;
- continuous-assessment average;
- examination-component average;
- CA minus examination gap;
- attendance percentage;
- number of subjects below 50;
- strongest subject score;
- weakest subject score;
- score consistency/variability across subjects;
- change from earliest to latest available term.

### Required preset scatter views

Provide one-click presets or a preset dropdown:

1. **CA versus Examination**
   - X: CA average
   - Y: examination-component average scaled to a comparable 0–100 percentage where appropriate
   - identifies exam underperformance, CA underperformance, and balanced students.

2. **Attendance versus Performance**
   - X: attendance percentage
   - Y: term average
   - only when valid attendance denominator/data exists;
   - show a warning when attendance data is not comparable.

3. **Earlier Term versus Latest Term**
   - X: earliest available term average
   - Y: latest available term average
   - include a `y = x` reference line;
   - dots above the line improved; below declined.

4. **Average versus Consistency**
   - X: term average
   - Y: within-student subject-score standard deviation or another clearly documented variability metric;
   - helps identify high-performing but uneven students and low-performing consistent students.

5. **Performance versus Subjects Below Pass Mark**
   - X: term average
   - Y: number of assessed subjects below 50.

### Scatter behaviour

Use Plotly scatter charts with:

- student name in hover information;
- all relevant X/Y values in hover;
- term, status, attendance, and number assessed where relevant;
- readable point size;
- opacity that allows clusters to be seen;
- median or class-average reference lines;
- informative quadrant labels where useful;
- no 3D charts.

Where supported by the installed Streamlit version, enable point, box, and lasso selection. Display selected students in a table below the chart so a teacher can form an intervention group.

### Outlier detection

Outlier detection must be deterministic, cautious, and explainable.

Implement robust univariate outlier flags using either:

- the IQR rule (`1.5 × IQR`), or
- Median Absolute Deviation (MAD).

Prefer MAD when the class has enough valid observations. Fall back gracefully for small or constant samples.

Flag outliers separately for:

- unusually low/high term average;
- unusually large CA-exam gap;
- unusually large improvement/decline;
- unusually high cross-subject variability.

Do not label a child simply as an “outlier” in teacher-facing text. Use neutral labels such as:

- `Unusual score pattern`
- `Large CA–exam difference`
- `Marked improvement`
- `Marked decline`
- `Uneven subject profile`

Every flag must include a plain-language explanation and the metric that triggered it.

For bivariate scatter plots, also identify visually unusual points by standardising both axes with robust statistics and calculating a robust distance from the class centre. Use this only as a secondary visual flag, not a diagnosis.

Do not use machine learning clustering in the MVP.

### Pattern table

Below the scatter chart, show a sortable table containing:

- student;
- X metric;
- Y metric;
- class status;
- robust pattern flag;
- short interpretation.

## 13. Subject Analysis

Provide:

- term selector;
- subject selector;
- subject average;
- median;
- highest;
- lowest;
- pass rate;
- number assessed;
- score-distribution histogram;
- ranked student table;
- CA versus examination scatter plot for the selected subject;
- subject trend by term.

For the subject scatter plot, each dot is a student. Include class-average reference lines and flag large CA-exam differences.

Always display the number of students included in a subject average, especially for Ga and Twi.

## 14. Student Drill-down

Provide a student selector based on matched students.

Show:

- available terms;
- term averages;
- attendance by term;
- trend status;
- average trend line;
- subject scores by term;
- CA versus examination comparison;
- detailed assessment table;
- teacher remarks;
- student radar/spider chart;
- deterministic insights.

### Student radar/spider chart

Use Plotly `go.Scatterpolar` and provide controls for:

- selected term;
- optional comparison term;
- show/hide class average.

The chart should display:

- the student's subject scores;
- the class subject averages for the same term as a comparison polygon;
- optional second student-term polygon for change comparison;
- radial scale 0–100;
- no value for an unassessed subject rather than zero;
- hover details with student score, class average, and difference.

Do not combine Ga and Twi. Display only the Ghanaian language actually assessed for the student, while retaining other relevant class subjects.

### Deterministic student insights

Generate supportive rule-based observations such as:

- strongest three subjects in the latest selected term;
- up to three subjects requiring support;
- subjects at least 10 points above/below class average;
- largest improvement and decline across terms;
- persistent low scores across multiple terms;
- large CA-exam gaps;
- uneven subject profile;
- attendance concern only when denominator and comparability are valid.

Do not diagnose learning disabilities, motivation, family circumstances, intelligence, or medical issues.

## 15. Status and trend rules

Place thresholds in `config.py`.

Default single-term statuses:

- `Urgent Support`: term average below 50, or four or more assessed subjects below 50;
- `Monitor`: term average 50–59.49, or two to three assessed subjects below 50;
- `Strong`: term average 75 or above;
- otherwise `On Track`.

Cross-term trends:

- `Improving`: latest average at least 5 percentage points above earliest;
- `Declining`: latest average at least 5 points below earliest;
- otherwise `Stable`.

These labels are decision-support indicators, not final teacher judgements.

## 16. Data Quality

Display filterable tables for:

- errors;
- warnings;
- unassessed students;
- incomplete subject records;
- duplicate names;
- unmatched names;
- fuzzy-match suggestions;
- both Ga and Twi assessed;
- attendance-comparability concerns.

Each message must tell the teacher what to check in the source workbook.

Show a validation summary card for each supplied term:

- file name;
- students found;
- subjects found;
- valid assessment records;
- errors;
- warnings;
- accepted/rejected status.

## 17. Downloads

After successful analysis, generate:

### `combined_student_results.xlsx`

Sheets:

- `Assessments`
- `Student Term Summary`
- `Subject Term Summary`
- `Pattern Flags`
- `Data Quality`

### CSV downloads

- `student_term_summary.csv`
- `subject_term_summary.csv`
- `pattern_flags.csv`

Use in-memory buffers (`io.BytesIO`) where practical. Do not expose server file paths.

PDF export is not required in the MVP.

## 18. Privacy and security

Student names and marks are sensitive.

Implement these safeguards:

- `.xlsx` only;
- maximum upload size documented and configured where possible;
- no macro execution;
- no formula execution;
- no external workbook links used;
- no raw student data in logs;
- no database persistence;
- no analytics service receiving uploaded data;
- session-scoped state;
- clear-session action removes current data;
- visible privacy notice;
- secrets never committed;
- `.gitignore` excludes `.streamlit/secrets.toml`, uploads, exports, and local data.

Add an optional simple password gate using Streamlit secrets or environment variables:

```toml
APP_PASSWORD = "replace-me"
```

If no password is configured, the app may run openly for local development. Explain in the README that a simple password gate is only MVP protection and not full school-grade authentication.

Do not include sample workbooks containing real pupils in a public repository. Keep `sample_data/.gitkeep` and explain how the developer can add local fixtures privately.

## 19. Streamlit performance and state

Use:

- `st.cache_data` only for pure transformations keyed by uploaded file bytes and relevant inputs;
- `st.session_state` for current user analysis;
- `st.form` for upload/analysis submission where useful;
- unique widget/chart keys;
- `st.dataframe` for sortable/filterable tables;
- `st.plotly_chart(..., width="stretch")` or the installed-version equivalent.

Do not cache sensitive results across users in a way that leaks data. If uncertain, prefer session processing over shared caching.

Handle reruns cleanly and avoid recomputing all work when the teacher changes only a dashboard filter.

## 20. Testing requirements

Write meaningful Pytest tests.

At minimum test:

- exact parsing of all twelve subject blocks;
- fallback subject-layout detection;
- blank trailing rows;
- score formula;
- Excel-compatible rounding edge cases;
- every grade boundary;
- fully blank subject as `not_assessed`;
- partial subject as `incomplete`;
- invalid ranges;
- Ga/Twi handling;
- name normalisation;
- exact term matching;
- fuzzy suggestion without automatic merge;
- term averages excluding missing subjects;
- unassessed students excluded from class average;
- subject averages using assessed pupils only;
- attendance percentage calculation and invalid-denominator handling;
- CA average and exam average calculations;
- subject-score variability;
- change between earliest/latest terms;
- IQR/MAD outlier flags;
- no false outlier when all values are equal;
- robust behaviour with very small classes;
- radar chart data contains valid subject/value pairs and excludes missing alternatives;
- scatter dataset has one row per valid student;
- selected-student table generation;
- export workbook contains all required sheets.

Create small synthetic in-memory workbooks for most tests.

Also add integration tests using the three supplied workbooks when locally present. Skip them clearly when fixtures are absent.

For the supplied workbooks explicitly verify:

- each has `Source`;
- expected subject blocks are detected;
- the third-term pupil with no assessment marks is classified as unassessed, not a genuine zero performer;
- Ga/Twi averages use only assessed pupils;
- the parser does not depend on identical row order.

## 21. README requirements

Write a practical README containing:

- product purpose;
- screenshots placeholders;
- required Python version;
- exact local setup commands;
- where to place private sample files;
- scoring formula;
- missing-data rules;
- Ga/Twi rules;
- explanation of radar charts;
- explanation of scatter plots and pattern flags;
- warning that correlation does not prove causation;
- how to run tests;
- Streamlit Community Cloud deployment;
- Render deployment;
- optional password configuration;
- privacy limitations;
- known MVP limitations;
- version-two ideas.

## 22. Development sequence

Work in this order.

### Phase 1: Inspect and document

- inspect all sample workbooks;
- confirm rows, columns, headers, merged cells, formulas, and data inconsistencies;
- write `IMPLEMENTATION_PLAN.md`;
- document assumptions and differences between terms.

### Phase 2: Parser and domain rules

- implement models;
- implement subject/header normalisation;
- implement parsing;
- implement scoring and grading;
- implement validation;
- add tests;
- run and fix tests.

### Phase 3: Matching and analytics

- implement cross-term matching;
- implement summaries;
- implement status and trend rules;
- implement scatter metrics;
- implement robust pattern flags;
- add tests;
- run and fix tests.

### Phase 4: Charts

- implement reusable chart functions;
- class radar chart;
- student-versus-class radar chart;
- term and subject trends;
- heatmap;
- grade distribution;
- scatter explorer presets;
- scatter selection table;
- ensure missing data is not plotted as zero.

### Phase 5: Streamlit UI

- build sidebar uploads;
- build state management;
- build all six tabs;
- connect filters and charts;
- ensure one rejected term does not remove valid terms;
- make the layout usable on a normal laptop screen.

### Phase 6: Exports and deployment

- implement Excel and CSV downloads;
- add Streamlit config;
- add optional password gate;
- add `render.yaml` and optional Dockerfile;
- write README;
- run full tests;
- launch locally;
- analyse the sample workbooks end to end;
- fix calculation, state, chart, and layout issues.

## 23. Definition of done

The project is complete only when:

- `streamlit run app.py` starts successfully;
- one, two, or three terms can be uploaded;
- the real sample files can be analysed together;
- calculations reproduce the workbook rules;
- blanks are not silently converted to zero;
- an unassessed student is excluded from class averages;
- Ga and Twi are handled as alternatives;
- students match across terms without relying on row order;
- the class radar chart works;
- the student-versus-class radar chart works;
- each scatter point represents one student;
- preset scatter views work;
- hover information identifies students;
- selected scatter points can be listed when supported;
- pattern flags are cautious and explainable;
- Data Quality messages are useful;
- exports work;
- no uploaded data is intentionally persisted;
- tests pass;
- Streamlit and Render deployment files exist;
- README commands are exact and tested.

## 24. Do not do these things

- Do not use workbook Total or Position as authoritative.
- Do not treat missing marks as zero.
- Do not count a blank alternative Ghanaian language as failure.
- Do not hardcode sample students or class size.
- Do not rely on identical row order across terms.
- Do not automatically merge fuzzy name matches.
- Do not use global mutable user data.
- Do not upload student records to AI services.
- Do not add generative AI.
- Do not add machine-learning clustering.
- Do not imply that a scatter-plot relationship proves causation.
- Do not call a student an “outlier” in visible teacher-facing labels.
- Do not add a database.
- Do not over-engineer the architecture.
- Do not prioritise appearance over calculation correctness.
- Do not leave placeholder functions or mocked critical logic.

## 25. Initial instruction to Claude Code

Read this specification completely before modifying the repository.

Then:

1. Inspect the real spreadsheets in `sample_data/`.
2. Write `IMPLEMENTATION_PLAN.md` before production code.
3. Build the parser and tests first.
4. Verify calculations against the sample workbooks.
5. Build analytics and robust pattern flags.
6. Build radar and scatter visualisations.
7. Build the Streamlit interface.
8. Add exports and deployment files.
9. Run the full test suite.
10. Run the application locally and analyse all supplied sample files.
11. Fix all obvious runtime, calculation, state, chart, and layout errors.

Do not stop after scaffolding. Create a functioning application.

Do not ask for approval after each phase unless a genuinely blocking ambiguity remains after inspecting the workbooks. Make reasonable documented assumptions and continue.

## 26. Final delivery from Claude Code

At completion, report:

1. what was implemented;
2. the final project tree;
3. exact commands to install, test, and run locally;
4. exact Streamlit Community Cloud deployment steps;
5. exact Render deployment settings;
6. assumptions made about the workbook;
7. test results;
8. known MVP limitations;
9. sensible version-two enhancements.

Do not merely describe code that should exist. Create the files, run the tests, run the app, and fix errors before reporting completion.
