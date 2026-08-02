"""Student Performance Analyser -- Streamlit entry point.

Composition and page rendering only. Parsing, scoring, matching, analytics, outlier
detection, charts, insights, and exports all live in src/student_analyser/.
"""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parent / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import pandas as pd
import streamlit as st

from student_analyser import charts
from student_analyser.analytics import (
    available_terms_ordered,
    class_all_terms_kpis,
    class_term_kpis,
    combine_terms,
    scatter_dataset,
    student_overview,
    student_term_summary,
    subject_term_summary,
)
from student_analyser.config import PASS_MARK
from student_analyser.exports import (
    build_combined_workbook,
    build_data_quality_dataframe,
    dataframe_to_csv_buffer,
)
from student_analyser.insights import generate_student_insights
from student_analyser.matching import build_student_keys
from student_analyser.outliers import compute_pattern_flags, flag_bivariate_outliers
from student_analyser.ui_helpers import (
    clear_session,
    format_score,
    humanize_subject,
    init_session_state,
    parse_uploaded_file,
    password_gate,
)
from student_analyser.validation import build_term_summary_cards, collect_cross_term_issues

st.set_page_config(page_title="Student Performance Analyser", page_icon="📊", layout="wide")

st.markdown(
    """
    <style>
    div[data-testid="stMetricValue"] { font-size: 1.35rem; }
    div[data-testid="stMetric"] { background: #fcfcfb; border: 1px solid #e1e0d9; border-radius: 8px; padding: 0.6rem 0.8rem; }
    </style>
    """,
    unsafe_allow_html=True,
)

if not password_gate():
    st.stop()

init_session_state()

# =========================================================================================
# Sidebar
# =========================================================================================
with st.sidebar:
    st.header("Student Performance Analyser")
    st.caption("Upload one, two, or three term result workbooks (.xlsx) to begin.")

    with st.form("upload_form"):
        academic_year = st.text_input(
            "Academic year", value=st.session_state.get("academic_year") or "", placeholder="e.g. 2025/2026"
        )
        class_name = st.text_input(
            "Class name", value=st.session_state.get("class_name") or "", placeholder="e.g. Grade Six"
        )
        nonce = st.session_state["uploader_nonce"]
        file_first = st.file_uploader("First Term workbook", type=["xlsx"], key=f"upload_first_{nonce}")
        file_second = st.file_uploader("Second Term workbook", type=["xlsx"], key=f"upload_second_{nonce}")
        file_third = st.file_uploader("Third Term workbook", type=["xlsx"], key=f"upload_third_{nonce}")
        analyse_clicked = st.form_submit_button("Analyse Results", type="primary", width="stretch")

    clear_clicked = st.button("Clear Session", width="stretch")

    st.divider()
    st.caption(
        "🔒 **Privacy notice.** Uploaded workbooks are processed only for this browser session. "
        "Nothing is written to a database, sent to any AI service, or shared between users. "
        "Click **Clear Session** to remove all uploaded data immediately."
    )

if clear_clicked:
    clear_session()
    st.rerun()

if analyse_clicked:
    uploads = [("First Term", file_first), ("Second Term", file_second), ("Third Term", file_third)]
    uploads = [(term, f) for term, f in uploads if f is not None]

    if not uploads:
        st.sidebar.error("Please upload at least one term workbook before analysing.")
    elif not academic_year.strip() or not class_name.strip():
        st.sidebar.error("Please enter both an academic year and a class name.")
    else:
        with st.spinner("Reading and validating workbooks..."):
            parsed_terms = [
                parse_uploaded_file(
                    f.getvalue(),
                    filename=f.name,
                    term=term,
                    academic_year=academic_year.strip(),
                    class_name=class_name.strip(),
                )
                for term, f in uploads
            ]
            accepted_terms = [pt for pt in parsed_terms if pt.accepted]

            st.session_state["academic_year"] = academic_year.strip()
            st.session_state["class_name"] = class_name.strip()
            st.session_state["parsed_terms"] = parsed_terms

            if not accepted_terms:
                st.session_state["analysis_ready"] = False
                st.sidebar.error("None of the uploaded workbooks could be analysed. See the Data Quality tab for details.")
            else:
                names_by_term = {pt.term: [r.student_name for r in pt.records] for pt in accepted_terms}
                match_result = build_student_keys(names_by_term)
                combined_df = combine_terms(accepted_terms, match_result)
                student_summary = student_term_summary(combined_df)
                subject_summary = subject_term_summary(combined_df)
                overview = student_overview(student_summary)
                cross_term_issues = collect_cross_term_issues(accepted_terms, match_result)

                st.session_state["match_result"] = match_result
                st.session_state["combined_df"] = combined_df
                st.session_state["student_summary"] = student_summary
                st.session_state["subject_summary"] = subject_summary
                st.session_state["overview"] = overview
                st.session_state["cross_term_issues"] = cross_term_issues
                st.session_state["analysis_ready"] = True
                rejected = [pt for pt in parsed_terms if not pt.accepted]
                if rejected:
                    st.sidebar.warning(f"{len(rejected)} term(s) could not be used and were skipped. See Data Quality.")
                st.sidebar.success(f"Analysed {len(accepted_terms)} term(s).")

# =========================================================================================
# Main area
# =========================================================================================
st.title("📊 Student Performance Analyser")

if not st.session_state.get("analysis_ready"):
    st.markdown(
        """
        Upload first-, second-, and/or third-term result workbooks in the sidebar, then click
        **Analyse Results**. This tool will:

        - read only the `Source` worksheet of each workbook;
        - recalculate every subject score from the raw Test 1 / Test 2 / Group Work / Project
          Work / Examination marks (workbook totals and positions are never trusted);
        - match students across terms by name, without relying on row order;
        - show class-level, subject-level, and individual-student dashboards;
        - let you download a cleaned combined workbook and summary CSVs.

        You can upload just one term, or all three. Ga and Twi are treated as alternative
        language subjects -- a blank one is not counted as a failure.
        """
    )
    parsed_terms = st.session_state.get("parsed_terms")
    if parsed_terms:
        st.subheader("Last upload result")
        cards = build_term_summary_cards(parsed_terms)
        st.dataframe(pd.DataFrame(cards), width="stretch", hide_index=True)
        for pt in parsed_terms:
            for issue in pt.errors:
                st.error(f"**{pt.term}** ({pt.filename}): {issue.message}")
    st.stop()

parsed_terms = st.session_state["parsed_terms"]
accepted_terms = [pt for pt in parsed_terms if pt.accepted]
match_result = st.session_state["match_result"]
combined_df = st.session_state["combined_df"]
student_summary = st.session_state["student_summary"]
subject_summary = st.session_state["subject_summary"]
overview = st.session_state["overview"]
cross_term_issues = st.session_state["cross_term_issues"]
terms_available = available_terms_ordered(student_summary["term"].unique()) if not student_summary.empty else []
pattern_flags_all = compute_pattern_flags(student_summary, overview, term=None)

tab_overview, tab_pattern, tab_subject, tab_student, tab_quality, tab_downloads = st.tabs(
    ["Class Overview", "Pattern Explorer", "Subject Analysis", "Student Drill-down", "Data Quality", "Downloads"]
)

# =========================================================================================
# Class Overview
# =========================================================================================
with tab_overview:
    term_choice = st.selectbox("Term", ["All Available Terms", *terms_available], key="overview_term")

    if term_choice == "All Available Terms":
        kpis = class_all_terms_kpis(student_summary, subject_summary)
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Matched students", kpis["matched_students"])
        c2.metric("Latest class average", format_score(kpis["latest_class_average"]))
        c3.metric("Average change (earliest→latest)", format_score(kpis["average_change"]))
        c4.metric("Improving", kpis["number_improving"])
        c5.metric("Declining", kpis["number_declining"])
        if kpis["subject_with_greatest_improvement"]:
            st.caption(f"Subject with greatest improvement: **{humanize_subject(kpis['subject_with_greatest_improvement'])}**")
        display_terms = terms_available
    else:
        kpis = class_term_kpis(student_summary, subject_summary, term_choice)
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Assessed students", kpis["assessed_students"])
        c2.metric("Class average", format_score(kpis["class_average"]))
        c3.metric("Median score", format_score(kpis["median_score"]))
        c4.metric("Pass rate", f"{kpis['pass_rate'] * 100:.0f}%" if kpis["pass_rate"] is not None else "—")
        c5.metric("Needing support", kpis["students_needing_support"])
        c6.metric("Strongest subject", humanize_subject(kpis["strongest_subject"]) or "—")
        display_terms = [term_choice]

    col_a, col_b = st.columns(2)
    with col_a:
        st.plotly_chart(charts.class_average_trend_chart(student_summary), width="stretch", key="chart_class_trend")
    with col_b:
        grade_subset = student_summary[student_summary["term"].isin(display_terms)] if display_terms else student_summary
        st.plotly_chart(charts.grade_distribution_chart(grade_subset), width="stretch", key="chart_grade_dist")

    st.plotly_chart(charts.grouped_subject_bar_chart(subject_summary), width="stretch", key="chart_subject_bar")

    st.subheader("Class radar chart")
    st.caption("Pattern recognition, not ranking -- see the ranked subject table below for exact standings.")
    radar_terms = display_terms if term_choice != "All Available Terms" else terms_available
    st.plotly_chart(charts.class_radar_chart(subject_summary, radar_terms), width="stretch", key="chart_class_radar")
    ranked_subjects = subject_summary[subject_summary["term"].isin(radar_terms)].sort_values("average", ascending=False).copy()
    ranked_subjects["subject"] = ranked_subjects["subject"].map(humanize_subject)
    st.dataframe(
        ranked_subjects.rename(
            columns={
                "term": "Term",
                "subject": "Subject",
                "average": "Average",
                "median": "Median",
                "assessed_count": "Assessed",
                "pass_rate": "Pass rate",
            }
        )[["Term", "Subject", "Average", "Median", "Assessed", "Pass rate"]],
        width="stretch",
        hide_index=True,
    )

    st.subheader("Student performance table")
    table_subset = student_summary[student_summary["term"].isin(display_terms)].copy()
    table_subset = table_subset.rename(
        columns={
            "matched_display_name": "Student",
            "term": "Term",
            "term_average": "Term average",
            "subjects_below_50": "Subjects below 50",
            "status": "Status",
            "attendance": "Attendance",
        }
    )
    st.dataframe(
        table_subset[["Student", "Term", "Term average", "Subjects below 50", "Status", "Attendance"]],
        width="stretch",
        hide_index=True,
    )

    st.subheader("Student-by-subject heatmap")
    heatmap_term = display_terms[-1] if display_terms else None
    if heatmap_term:
        st.caption(f"Showing {heatmap_term}. Blank cells are unassessed subjects, not zero scores.")
        st.plotly_chart(
            charts.subject_heatmap_chart(combined_df[combined_df["term"] == heatmap_term]),
            width="stretch",
            key="chart_heatmap",
        )

# =========================================================================================
# Pattern Explorer
# =========================================================================================
with tab_pattern:
    st.caption(
        "Each dot is one student. Use this to spot clusters, unusual patterns, and possible "
        "intervention groups -- a relationship shown here does not prove a cause."
    )

    METRIC_OPTIONS = {
        "Term average": "term_average",
        "CA average (0-100)": "ca_average",
        "Exam average (0-100)": "exam_average",
        "CA minus Exam gap": "ca_minus_exam_gap",
        "Attendance (raw figure, no denominator in source data)": "attendance",
        "Subjects below 50": "subjects_below_50",
        "Strongest subject score": "strongest_subject_score",
        "Weakest subject score": "weakest_subject_score",
        "Score consistency (std dev across subjects)": "variability",
        "Change (earliest to latest term)": "change_from_earliest_to_latest",
    }
    PRESETS = [
        "Custom",
        "CA versus Examination",
        "Attendance versus Performance",
        "Earlier Term versus Latest Term",
        "Average versus Consistency",
        "Performance versus Subjects Below Pass Mark",
    ]

    ctrl1, ctrl2, ctrl3 = st.columns(3)
    with ctrl1:
        pe_term = st.selectbox("Term", terms_available, key="pe_term") if terms_available else None
    with ctrl2:
        preset = st.selectbox("Preset view", PRESETS, key="pe_preset")
    with ctrl3:
        min_assessed = st.slider("Minimum subjects assessed", 0, 12, 0, key="pe_min_assessed")

    ctrl4, ctrl5, ctrl6, ctrl7 = st.columns(4)
    with ctrl4:
        color_choice = st.selectbox("Colour by", ["None", "Status"], key="pe_color")
    with ctrl5:
        show_labels = st.checkbox("Show student labels", value=False, key="pe_labels")
    with ctrl6:
        show_median = st.checkbox("Show class median lines", value=True, key="pe_median")
    with ctrl7:
        show_outliers = st.checkbox("Show robust pattern flags", value=True, key="pe_outliers")

    data = scatter_dataset(student_summary, overview, pe_term) if pe_term else pd.DataFrame()
    if min_assessed and not data.empty:
        data = data[data["subjects_assessed_count"] >= min_assessed]

    color_col = "status" if color_choice == "Status" else None

    if preset == "Earlier Term versus Latest Term":
        multi_term_data = overview.dropna(subset=["change"])
        if multi_term_data.empty:
            st.info("Upload at least two terms to use this preset.")
        else:
            outlier_mask = flag_bivariate_outliers(multi_term_data["earliest_average"], multi_term_data["latest_average"]) if show_outliers else None
            fig = charts.scatter_plot(
                multi_term_data,
                "earliest_average",
                "latest_average",
                color_col=None,
                x_title="Earliest term average",
                y_title="Latest term average",
                show_labels=show_labels,
                show_diagonal=True,
                outlier_mask=outlier_mask,
                title="Earlier Term versus Latest Term",
            )
            st.plotly_chart(fig, width="stretch", key="chart_pe_main")
            st.caption("Dots above the diagonal line improved; dots below declined.")
    elif data.empty:
        st.info("No assessed students match the current filters for this term.")
    else:
        if preset == "CA versus Examination":
            x_col, y_col, x_title, y_title = "ca_average", "exam_average", "CA average (0-100)", "Exam average (0-100)"
        elif preset == "Attendance versus Performance":
            x_col, y_col, x_title, y_title = "attendance", "term_average", "Attendance (raw figure)", "Term average"
            st.warning(
                "The source workbooks do not include an attendance denominator, so this is the raw "
                "attendance figure, not a percentage, and may not be comparable between terms."
            )
        elif preset == "Average versus Consistency":
            x_col, y_col, x_title, y_title = "term_average", "variability", "Term average", "Score consistency (std dev)"
        elif preset == "Performance versus Subjects Below Pass Mark":
            x_col, y_col, x_title, y_title = "term_average", "subjects_below_50", "Term average", "Subjects below 50"
        else:
            xc1, xc2 = st.columns(2)
            with xc1:
                x_label = st.selectbox("X-axis metric", list(METRIC_OPTIONS.keys()), index=0, key="pe_x")
            with xc2:
                y_label = st.selectbox("Y-axis metric", list(METRIC_OPTIONS.keys()), index=1, key="pe_y")
            x_col, y_col, x_title, y_title = METRIC_OPTIONS[x_label], METRIC_OPTIONS[y_label], x_label, y_label

        outlier_mask = flag_bivariate_outliers(data[x_col], data[y_col]) if show_outliers else None
        fig = charts.scatter_plot(
            data,
            x_col,
            y_col,
            color_col=color_col,
            hover_extra_cols=["term", "status", "attendance", "subjects_assessed_count"],
            x_title=x_title,
            y_title=y_title,
            show_labels=show_labels,
            show_median_lines=show_median,
            outlier_mask=outlier_mask,
            title=preset if preset != "Custom" else f"{y_title} vs {x_title}",
        )
        event = st.plotly_chart(
            fig, width="stretch", key="chart_pe_main", on_select="rerun", selection_mode=("points", "box", "lasso")
        )
        selected_points = event.selection.point_indices if event and event.selection else []
        if selected_points:
            selected_names = data.iloc[selected_points]["matched_display_name"].tolist()
            st.subheader(f"Selected students ({len(selected_names)})")
            st.dataframe(data.iloc[selected_points][["matched_display_name", x_col, y_col, "status"]], width="stretch", hide_index=True)

    st.subheader("Pattern table")
    if pe_term:
        term_flags = pattern_flags_all[pattern_flags_all["term"] == pe_term] if not pattern_flags_all.empty else pd.DataFrame()
        flags_by_student = term_flags.groupby("matched_display_name").apply(
            lambda g: "; ".join(g["flag"]), include_groups=False
        ) if not term_flags.empty else pd.Series(dtype=str)
        explanations_by_student = term_flags.groupby("matched_display_name").apply(
            lambda g: " | ".join(g["explanation"]), include_groups=False
        ) if not term_flags.empty else pd.Series(dtype=str)
        pattern_table = student_summary[student_summary["term"] == pe_term][
            ["matched_display_name", "term_average", "status"]
        ].copy()
        pattern_table["Pattern flag"] = pattern_table["matched_display_name"].map(flags_by_student).fillna("—")
        pattern_table["Interpretation"] = pattern_table["matched_display_name"].map(explanations_by_student).fillna("")
        st.dataframe(
            pattern_table.rename(columns={"matched_display_name": "Student", "term_average": "Term average", "status": "Class status"}),
            width="stretch",
            hide_index=True,
        )

# =========================================================================================
# Subject Analysis
# =========================================================================================
with tab_subject:
    sa1, sa2 = st.columns(2)
    with sa1:
        sa_term = st.selectbox("Term", terms_available, key="sa_term") if terms_available else None
    subjects_this_term = sorted(subject_summary[subject_summary["term"] == sa_term]["subject"].unique()) if sa_term else []
    with sa2:
        sa_subject = st.selectbox("Subject", subjects_this_term, format_func=humanize_subject, key="sa_subject") if subjects_this_term else None

    if sa_term and sa_subject:
        row = subject_summary[(subject_summary["term"] == sa_term) & (subject_summary["subject"] == sa_subject)].iloc[0]
        c1, c2, c3, c4, c5, c6 = st.columns(6)
        c1.metric("Average", format_score(row["average"]))
        c2.metric("Median", format_score(row["median"]))
        c3.metric("Highest", format_score(row["highest"]))
        c4.metric("Lowest", format_score(row["lowest"]))
        c5.metric("Pass rate", f"{row['pass_rate'] * 100:.0f}%")
        c6.metric("Assessed", int(row["assessed_count"]))
        if sa_subject in ("GA", "TWI"):
            st.caption(f"{humanize_subject(sa_subject)} average is based on only the {int(row['assessed_count'])} students who took it.")

        subject_rows = combined_df[
            (combined_df["term"] == sa_term) & (combined_df["subject"] == sa_subject) & (combined_df["assessment_status"] == "assessed")
        ].copy()

        col_hist, col_scatter = st.columns(2)
        with col_hist:
            import plotly.express as px

            hist_fig = px.histogram(subject_rows, x="final_score", nbins=10, color_discrete_sequence=[charts.SERIES_COLORS[0]])
            hist_fig.update_layout(title=f"{humanize_subject(sa_subject)} score distribution", plot_bgcolor="#fcfcfb", paper_bgcolor="#fcfcfb")
            hist_fig.add_vline(x=PASS_MARK, line_dash="dot", line_color=charts.MUTED_TEXT, annotation_text="pass mark")
            st.plotly_chart(hist_fig, width="stretch", key="chart_subject_hist")
        with col_scatter:
            subject_rows["ca_pct"] = subject_rows["ca_score"] * 2
            subject_rows["exam_pct"] = subject_rows["exam_component"] * 2
            scatter_fig = charts.scatter_plot(
                subject_rows,
                "ca_pct",
                "exam_pct",
                x_title="CA (0-100)",
                y_title="Exam (0-100)",
                show_median_lines=True,
                title=f"{humanize_subject(sa_subject)}: CA vs Examination",
            )
            st.plotly_chart(scatter_fig, width="stretch", key="chart_subject_scatter")

        st.subheader("Ranked students")
        ranked = subject_rows.sort_values("final_score", ascending=False)[["matched_display_name", "final_score", "grade", "ca_score", "exam_component"]]
        st.dataframe(
            ranked.rename(columns={"matched_display_name": "Student", "final_score": "Final score", "grade": "Grade", "ca_score": "CA (raw 0-50)", "exam_component": "Exam (raw 0-50)"}),
            width="stretch",
            hide_index=True,
        )

        st.subheader("Subject trend by term")
        trend_data = subject_summary[subject_summary["subject"] == sa_subject]
        trend_fig = charts.scatter_plot  # placeholder avoided; build directly below
        import plotly.graph_objects as go

        ordered = available_terms_ordered(trend_data["term"].unique())
        trend_fig = go.Figure()
        trend_fig.add_trace(
            go.Scatter(
                x=ordered,
                y=[trend_data.set_index("term").loc[t, "average"] for t in ordered],
                mode="lines+markers",
                marker=dict(size=10, color=charts.SERIES_COLORS[0]),
                line=dict(color=charts.SERIES_COLORS[0]),
            )
        )
        trend_fig.update_layout(title=f"{humanize_subject(sa_subject)} average by term", plot_bgcolor="#fcfcfb", paper_bgcolor="#fcfcfb")
        trend_fig.update_yaxes(range=[0, 100])
        st.plotly_chart(trend_fig, width="stretch", key="chart_subject_trend")

# =========================================================================================
# Student Drill-down
# =========================================================================================
with tab_student:
    student_names = sorted(overview["matched_display_name"].unique()) if not overview.empty else []
    selected_student = st.selectbox("Student", student_names, key="student_select") if student_names else None

    if selected_student:
        student_row = overview[overview["matched_display_name"] == selected_student].iloc[0]
        student_key = student_row["student_key"]
        student_terms = student_row["terms_present"]

        c1, c2, c3 = st.columns(3)
        c1.metric("Available terms", ", ".join(student_terms))
        c2.metric("Latest average", format_score(student_row["latest_average"]))
        c3.metric("Trend", student_row["trend"] or "Only one term available")

        drilldown_term = st.selectbox("Term to inspect", student_terms, index=len(student_terms) - 1, key="student_term")
        compare_options = ["None"] + [t for t in student_terms if t != drilldown_term]
        compare_term = st.selectbox("Compare with", compare_options, key="student_compare_term")
        show_class_avg = st.checkbox("Show class average", value=True, key="student_show_class")

        student_all_rows = combined_df[combined_df["student_key"] == student_key]
        student_term_rows = student_all_rows[(student_all_rows["term"] == drilldown_term) & (student_all_rows["assessment_status"] == "assessed")]
        class_subj_term = subject_summary[subject_summary["term"] == drilldown_term]

        comp_rows = None
        if compare_term != "None":
            comp_rows = student_all_rows[(student_all_rows["term"] == compare_term) & (student_all_rows["assessment_status"] == "assessed")]

        st.subheader("Student radar chart")
        radar_fig = charts.student_vs_class_radar_chart(
            student_term_rows,
            class_subj_term,
            student_name=selected_student,
            term=drilldown_term,
            comparison_student_subjects=comp_rows,
            comparison_term=compare_term if compare_term != "None" else None,
            show_class_average=show_class_avg,
        )
        st.plotly_chart(radar_fig, width="stretch", key="chart_student_radar")

        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Average trend")
            import plotly.graph_objects as go

            student_summary_rows = student_summary[student_summary["student_key"] == student_key]
            ordered = available_terms_ordered(student_summary_rows["term"].unique())
            trend_fig = go.Figure()
            trend_fig.add_trace(
                go.Scatter(
                    x=ordered,
                    y=[student_summary_rows.set_index("term").loc[t, "term_average"] for t in ordered],
                    mode="lines+markers",
                    marker=dict(size=10, color=charts.SERIES_COLORS[0]),
                    line=dict(color=charts.SERIES_COLORS[0]),
                    name=selected_student,
                )
            )
            trend_fig.update_layout(plot_bgcolor="#fcfcfb", paper_bgcolor="#fcfcfb")
            trend_fig.update_yaxes(range=[0, 100], title="Term average")
            st.plotly_chart(trend_fig, width="stretch", key="chart_student_trend")
        with col_b:
            st.subheader("Attendance by term")
            attendance_by_term = student_summary_rows.set_index("term")["attendance"].reindex(ordered)
            att_fig = go.Figure(go.Bar(x=ordered, y=attendance_by_term.values, marker_color=charts.SERIES_COLORS[1]))
            att_fig.update_layout(plot_bgcolor="#fcfcfb", paper_bgcolor="#fcfcfb", title="Raw attendance figure (no source denominator)")
            st.plotly_chart(att_fig, width="stretch", key="chart_student_attendance")

        st.subheader("CA versus Examination")
        ca_exam_fig = charts.scatter_plot(
            student_term_rows.assign(ca_pct=lambda d: d["ca_score"] * 2, exam_pct=lambda d: d["exam_component"] * 2),
            "ca_pct",
            "exam_pct",
            name_col="subject",
            x_title="CA (0-100)",
            y_title="Exam (0-100)",
            show_labels=True,
            title=f"{selected_student}: CA vs Examination ({drilldown_term})",
        )
        st.plotly_chart(ca_exam_fig, width="stretch", key="chart_student_ca_exam")

        st.subheader("Detailed assessment table")
        detail_cols = ["term", "subject", "assessment_status", "test_1", "test_2", "group_work", "project_work", "exam_score", "ca_score", "exam_component", "final_score", "grade"]
        detail = student_all_rows[detail_cols].copy()
        detail["subject"] = detail["subject"].map(humanize_subject)
        st.dataframe(detail.rename(columns={"term": "Term", "subject": "Subject", "assessment_status": "Status"}), width="stretch", hide_index=True)

        st.subheader("Teacher remarks")
        remarks = student_all_rows.drop_duplicates(subset=["term"])[["term", "teacher_remark", "conduct", "interest"]]
        for r in remarks.itertuples():
            st.markdown(f"**{r.term}** — {r.teacher_remark or '_no remark recorded_'}  \n*Conduct:* {r.conduct or '—'} · *Interest:* {r.interest or '—'}")

        st.subheader("Insights")
        earliest_term = student_row["earliest_term"]
        latest_term = student_row["latest_term"]
        student_insights = generate_student_insights(
            student_name=selected_student,
            selected_term=drilldown_term,
            all_terms_subject_rows=student_all_rows,
            class_subject_term_summary=class_subj_term,
            earliest_term=earliest_term,
            latest_term=latest_term,
        )
        if student_insights:
            for ins in student_insights:
                st.markdown(f"- {ins['text']}")
        else:
            st.caption("No notable patterns detected for this student and term.")

# =========================================================================================
# Data Quality
# =========================================================================================
with tab_quality:
    st.subheader("Term summary")
    cards = build_term_summary_cards(parsed_terms)
    st.dataframe(pd.DataFrame(cards), width="stretch", hide_index=True)

    all_issues_df = build_data_quality_dataframe(parsed_terms, cross_term_issues)

    severity_filter = st.multiselect("Severity", ["error", "warning", "info"], default=["error", "warning", "info"], key="dq_severity")
    category_options = sorted(all_issues_df["category"].dropna().unique()) if not all_issues_df.empty else []
    category_filter = st.multiselect("Category", category_options, default=category_options, key="dq_category")

    filtered = all_issues_df[all_issues_df["severity"].isin(severity_filter) & all_issues_df["category"].isin(category_filter)] if not all_issues_df.empty else all_issues_df
    st.dataframe(filtered, width="stretch", hide_index=True)

    st.subheader("Fuzzy name-match suggestions (never auto-merged)")
    if match_result and match_result.suggestions:
        suggestions_df = pd.DataFrame(
            [
                {"Name A": s.name_a, "Name B": s.name_b, "Similarity": s.similarity}
                for s in match_result.suggestions
            ]
        )
        st.dataframe(suggestions_df, width="stretch", hide_index=True)
        st.caption("These are suggestions only. Confirm manually in the source workbook if a rename is needed.")
    else:
        st.caption("No conservative fuzzy-match suggestions found.")

# =========================================================================================
# Downloads
# =========================================================================================
with tab_downloads:
    st.subheader("Combined workbook")
    data_quality_df = build_data_quality_dataframe(parsed_terms, cross_term_issues)
    workbook_buffer = build_combined_workbook(combined_df, student_summary, subject_summary, pattern_flags_all, data_quality_df)
    st.download_button(
        "Download combined_student_results.xlsx",
        data=workbook_buffer,
        file_name="combined_student_results.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        width="stretch",
    )

    st.subheader("CSV downloads")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.download_button(
            "student_term_summary.csv",
            data=dataframe_to_csv_buffer(student_summary),
            file_name="student_term_summary.csv",
            mime="text/csv",
            width="stretch",
        )
    with col2:
        st.download_button(
            "subject_term_summary.csv",
            data=dataframe_to_csv_buffer(subject_summary),
            file_name="subject_term_summary.csv",
            mime="text/csv",
            width="stretch",
        )
    with col3:
        st.download_button(
            "pattern_flags.csv",
            data=dataframe_to_csv_buffer(pattern_flags_all),
            file_name="pattern_flags.csv",
            mime="text/csv",
            width="stretch",
        )
