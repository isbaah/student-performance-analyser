# Student Performance Analyser

A small, dependable web app that lets a teacher upload first-, second-, and third-term Excel
result workbooks, combines them, and shows clear class-level and individual-student
performance dashboards. Built for a single class's own results — not a school-management
system, and it stores nothing between sessions.

## Screenshots

_Add screenshots here after your first local run:_

- `docs/screenshots/class-overview.png`
- `docs/screenshots/pattern-explorer.png`
- `docs/screenshots/student-drilldown.png`

## Required Python version

Python **3.11+** (developed and tested against 3.12).

## Exact local setup commands

```bash
# from the project root
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS/Linux
source .venv/bin/activate

pip install -r requirements-dev.txt   # includes requirements.txt + pytest

streamlit run app.py
```

The app opens at `http://localhost:8501`.

## Where to place private sample files

Real pupil result workbooks must never be committed to a public repository. Put your own
private `.xlsx` fixtures in `sample_data/` (already gitignored except for `.gitkeep`) —
that's also where the integration tests look for real workbooks, and where they're skipped
cleanly if the folder is empty.

## Scoring formula

Recalculated from the raw marks — the workbook's own Total/Position columns are never
trusted:

```python
ca_score = round((test_1 * 0.30 + test_2 + group_work + project_work) / 2, 0)
exam_component = exam_score / 2
final_score = ca_score + exam_component
```

Rounding matches Excel's `ROUND()` (half away from zero), not Python's default banker's
rounding — `round(2.5) == 3`, not `2`. Grade thresholds:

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

## Missing-data rules

- A subject with all five fields blank is `not_assessed`: excluded from every average, never
  shown as zero.
- A subject with some but not all five fields blank is `incomplete`: the final score is left
  blank (not silently filled with zero) and a warning is raised.
- A student with no assessed subjects in a term is excluded from that term's class average
  entirely.

## Ga/Twi rules

Ga and Twi are modelled as alternative Ghanaian-language subjects sharing one
`subject_group`. A blank alternative is not a failure. If both are filled in for a student,
both scores are kept and a warning is raised so the teacher can confirm which is correct.
Radar charts never combine them into one axis.

## Radar charts, explained

The class radar chart plots each assessed subject's class average on its own axis (0-100
scale); overlaying multiple terms shows how the whole subject mix shifted. The student radar
chart plots one student's own subject scores against the class average for the same term, with
an optional second term for before/after comparison. A subject the student wasn't assessed in
is left as a gap in the line, never plotted as zero.

## Scatter plots and pattern flags, explained

Each dot in the Pattern Explorer is one student. Preset views cover the most useful
relationships (CA vs Exam, Attendance vs Performance, Earlier vs Latest Term, Average vs
Consistency, Performance vs Subjects Below Pass Mark), or build a custom pair of metrics.
Pattern flags (e.g. "Unusual score pattern", "Large CA-exam difference") are computed with
robust statistics (Median Absolute Deviation, falling back to the IQR rule for small
classes) and are never labelled "outlier" in the interface — every flag includes a
plain-language explanation of what triggered it.

**Correlation shown on a scatter plot does not prove causation.** A relationship between two
metrics (e.g. attendance and performance) is a starting point for a conversation, not a
diagnosis.

## Running tests

```bash
pytest
```

Integration tests against the real sample workbooks are automatically skipped if
`sample_data/` has no `.xlsx` files.

## Streamlit Community Cloud deployment

1. Push this repository to GitHub (without any real pupil data — keep `sample_data/*.xlsx`
   out of the commit; `.gitignore` already excludes it).
2. On [share.streamlit.io](https://share.streamlit.io), create a new app pointing at this
   repo, branch, and `app.py` as the entry point.
3. `requirements.txt` is picked up automatically.
4. If you want the optional password gate, add it under the app's **Settings → Secrets**:
   ```toml
   APP_PASSWORD = "your-password-here"
   ```
5. Deploy. No other configuration is required.

## Render deployment

1. Push the repository to GitHub.
2. In Render, create a new **Web Service** from the repo. `render.yaml` in the repo root
   configures it automatically:
   - Build command: `pip install -r requirements.txt`
   - Start command: `streamlit run app.py --server.address 0.0.0.0 --server.port $PORT`
3. Set the `APP_PASSWORD` environment variable in the Render dashboard if you want the
   password gate (it's marked `sync: false` in `render.yaml`, so Render will prompt for it).
4. An optional `Dockerfile` is also included if you prefer Render's Docker runtime, but it is
   not required — the native Python runtime works directly from `requirements.txt`.

## Optional password configuration

Set `APP_PASSWORD` via `.streamlit/secrets.toml` (copy from `secrets.toml.example`) locally,
or via your host's secrets/environment variables in production. If unset, the app runs openly
— fine for local development, but this is **MVP-level protection only**, not full
school-grade authentication (no user accounts, no audit log, no rate limiting).

## Privacy limitations

- Uploaded workbooks are processed only in memory for the current browser session; nothing is
  written to a database or disk-persisted, and "Clear Session" removes it immediately.
- No data is sent to any AI or third-party analytics service.
- The password gate (if configured) is a single shared secret, not per-teacher accounts.
- Streamlit Community Cloud / Render logs may capture request metadata (not file contents) at
  the platform level — check your host's own log retention policy if that matters for your
  use case.

## Known MVP limitations

- **Attendance has no reliable denominator.** The `Source` sheet's `Attendance` column is a
  bare count with no "days possible" field, and the workbook's own report template hardcodes
  a guessed denominator that isn't real per-student data. The app therefore shows attendance
  as a raw figure and does not compute or display an attendance percentage.
- Fuzzy name-matching suggestions are surfaced for a teacher to review but are never applied
  automatically — a genuinely misspelled name across terms will show as two separate students
  until manually reconciled in the source workbook.
- Subject detection assumes the row 1 / row 2 header structure stays recognisable; a workbook
  with a fundamentally different layout falls back to the documented fixed column positions
  with a warning, which may be wrong if the layout changed in a different way.
- No PDF export.
- Single-class, single-session scope by design — there is no multi-class or multi-year
  comparison view.

## Version-two ideas

- Optional teacher-supplied attendance denominator (e.g. "school days this term") to unlock
  real attendance-percentage analysis.
- Multi-class comparison view for a head teacher / coordinator role.
- Saved fuzzy-match confirmations that persist within a session across re-uploads.
- PDF report generation per student.
- CSV/Google Sheets import as an alternative to `.xlsx` upload.
