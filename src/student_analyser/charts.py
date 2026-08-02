"""Plotly chart builders (Sections 11-13).

Colour choices follow a small validated palette (see dataviz skill / palette.md): a
three-slot categorical set (blue/orange/aqua) for any small "series" dimension (term,
student-vs-class, comparison), a fixed status palette for Urgent Support/Monitor/Strong/On
Track, and the sequential blue ramp for magnitude (heatmap cells, ordinal grade bars).

Every function here treats a missing value as an *absence*, never a zero: subjects a
student was not assessed in are left out of that student's trace/row entirely, so they
never render as a low point or a zero-height bar.
"""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from student_analyser.analytics import available_terms_ordered
from student_analyser.config import PASS_MARK
from student_analyser.scoring import grade_for_score

SERIES_COLORS = ["#2a78d6", "#eb6834", "#1baf7a"]
TERM_COLORS = {"First Term": "#2a78d6", "Second Term": "#eb6834", "Third Term": "#1baf7a"}
STATUS_COLORS = {
    "Urgent Support": "#d03b3b",
    "Monitor": "#fab219",
    "On Track": "#2a78d6",
    "Strong": "#0ca30c",
}
SEQUENTIAL_BLUE = ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#1c5cab", "#0d366b"]
GRID_COLOR = "#e1e0d9"
MUTED_TEXT = "#898781"
GRADE_ORDER = ["F", "E", "D", "C", "C+", "B", "B+", "A", "A+"]


def _subject_label(code: str) -> str:
    return code.replace("_", " ").title() if code else code


def _base_layout(fig: go.Figure, *, title: str | None = None) -> go.Figure:
    fig.update_layout(
        title=title,
        plot_bgcolor="#fcfcfb",
        paper_bgcolor="#fcfcfb",
        font=dict(color="#0b0b0b"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        margin=dict(l=40, r=20, t=60 if title else 30, b=40),
    )
    return fig


# --------------------------------------------------------------------------------------
# Radar / spider charts
# --------------------------------------------------------------------------------------


def class_radar_chart(subject_summary: pd.DataFrame, terms: list[str]) -> go.Figure:
    """One polygon per term, one axis per subject actually assessed in the selected terms.

    Ga and Twi are always separate axes (never averaged together). Hover shows the number
    of assessed pupils behind each point.
    """
    fig = go.Figure()
    subset = subject_summary[subject_summary["term"].isin(terms)]
    subjects = sorted(subset["subject"].unique())
    if not subjects:
        return _base_layout(fig, title="Class Subject Averages")

    labels = [_subject_label(s) for s in subjects]
    closed_labels = labels + [labels[0]]

    for i, term in enumerate(terms):
        term_data = subset[subset["term"] == term].set_index("subject")
        values = [term_data.loc[s, "average"] if s in term_data.index else None for s in subjects]
        counts = [term_data.loc[s, "assessed_count"] if s in term_data.index else 0 for s in subjects]
        closed_values = values + [values[0]]
        closed_counts = counts + [counts[0]]
        color = TERM_COLORS.get(term, SERIES_COLORS[i % len(SERIES_COLORS)])
        fig.add_trace(
            go.Scatterpolar(
                r=closed_values,
                theta=closed_labels,
                name=term,
                line=dict(color=color, width=2),
                fill="toself",
                opacity=0.75,
                customdata=closed_counts,
                hovertemplate="%{theta}: %{r:.1f} (n=%{customdata} assessed)<extra>" + term + "</extra>",
            )
        )

    fig.update_layout(
        polar=dict(radialaxis=dict(range=[0, 100], showline=True, gridcolor=GRID_COLOR)),
        showlegend=True,
    )
    return _base_layout(fig, title="Class Subject Averages")


def student_vs_class_radar_chart(
    student_subjects: pd.DataFrame,
    class_subject_summary_term: pd.DataFrame,
    *,
    student_name: str,
    term: str,
    comparison_student_subjects: pd.DataFrame | None = None,
    comparison_term: str | None = None,
    show_class_average: bool = True,
) -> go.Figure:
    """Student's own subject scores vs the class average for the same term.

    `student_subjects` / `comparison_student_subjects`: assessed-only subject rows for that
    student-term (one row per subject, columns include 'subject' and 'final_score'). Only the
    Ghanaian language the student actually took is shown; other class subjects are retained.
    """
    fig = go.Figure()

    student_taken = set(student_subjects["subject"])
    student_language = next((s for s in student_taken if s in ("GA", "TWI")), None)
    class_subjects = set(class_subject_summary_term["subject"])
    axes = sorted((class_subjects | student_taken) - ({"GA", "TWI"} - ({student_language} if student_language else set())))
    if not axes:
        return _base_layout(fig, title=f"{student_name} vs Class Average")

    labels = [_subject_label(s) for s in axes]
    closed_labels = labels + [labels[0]]

    student_by_subject = student_subjects.set_index("subject")["final_score"]
    class_by_subject = class_subject_summary_term.set_index("subject")["average"]

    student_values = [student_by_subject.get(s) for s in axes]
    fig.add_trace(
        go.Scatterpolar(
            r=student_values + [student_values[0]],
            theta=closed_labels,
            name=student_name,
            line=dict(color=SERIES_COLORS[0], width=2),
            fill="toself",
            opacity=0.6,
            hovertemplate="%{theta}<br>" + student_name + ": %{r:.1f}<extra></extra>",
        )
    )

    if show_class_average:
        class_values = [class_by_subject.get(s) for s in axes]
        diffs = [
            (student_values[i] - class_values[i]) if student_values[i] is not None and class_values[i] is not None else None
            for i in range(len(axes))
        ]
        fig.add_trace(
            go.Scatterpolar(
                r=class_values + [class_values[0]],
                theta=closed_labels,
                name=f"Class average ({term})",
                line=dict(color=SERIES_COLORS[1], width=2, dash="dot"),
                fill="toself",
                opacity=0.35,
                customdata=diffs + [diffs[0]],
                hovertemplate="%{theta}<br>Class average: %{r:.1f}<br>Difference: %{customdata:+.1f}<extra></extra>",
            )
        )

    if comparison_student_subjects is not None and not comparison_student_subjects.empty:
        comp_by_subject = comparison_student_subjects.set_index("subject")["final_score"]
        comp_values = [comp_by_subject.get(s) for s in axes]
        fig.add_trace(
            go.Scatterpolar(
                r=comp_values + [comp_values[0]],
                theta=closed_labels,
                name=f"{student_name} ({comparison_term})",
                line=dict(color=SERIES_COLORS[2], width=2, dash="dash"),
                fill="none",
                hovertemplate="%{theta}<br>" + f"{comparison_term}: " + "%{r:.1f}<extra></extra>",
            )
        )

    fig.update_layout(
        polar=dict(radialaxis=dict(range=[0, 100], showline=True, gridcolor=GRID_COLOR)),
        showlegend=True,
    )
    return _base_layout(fig, title=f"{student_name} vs Class Average - {term}")


# --------------------------------------------------------------------------------------
# Trend / distribution charts
# --------------------------------------------------------------------------------------


def class_average_trend_chart(student_summary: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if student_summary.empty:
        return _base_layout(fig, title="Class Average by Term")
    terms = available_terms_ordered(student_summary["term"].unique())
    averages = [student_summary.loc[student_summary["term"] == t, "term_average"].mean() for t in terms]
    fig.add_trace(
        go.Scatter(
            x=terms,
            y=averages,
            mode="lines+markers",
            marker=dict(size=10, color=SERIES_COLORS[0]),
            line=dict(color=SERIES_COLORS[0], width=2),
            hovertemplate="%{x}: %{y:.1f}<extra></extra>",
        )
    )
    fig.update_yaxes(range=[0, 100], gridcolor=GRID_COLOR, title="Class average")
    fig.update_xaxes(title="Term")
    return _base_layout(fig, title="Class Average by Term")


def grouped_subject_bar_chart(subject_summary: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if subject_summary.empty:
        return _base_layout(fig, title="Subject Averages by Term")
    data = subject_summary.copy()
    data["subject_label"] = data["subject"].map(_subject_label)
    terms = available_terms_ordered(data["term"].unique())
    subjects_order = sorted(data["subject_label"].unique())
    for term in terms:
        term_data = data[data["term"] == term].set_index("subject_label")
        y = [term_data.loc[s, "average"] if s in term_data.index else None for s in subjects_order]
        counts = [term_data.loc[s, "assessed_count"] if s in term_data.index else 0 for s in subjects_order]
        fig.add_trace(
            go.Bar(
                x=subjects_order,
                y=y,
                name=term,
                marker_color=TERM_COLORS.get(term, SERIES_COLORS[0]),
                customdata=counts,
                hovertemplate="%{x}<br>%{y:.1f} (n=%{customdata})<extra>" + term + "</extra>",
            )
        )
    fig.update_layout(barmode="group")
    fig.update_yaxes(range=[0, 100], gridcolor=GRID_COLOR, title="Average")
    fig.update_xaxes(title="Subject", tickangle=-35)
    return _base_layout(fig, title="Subject Averages by Term")


def grade_distribution_chart(student_summary_term_subset: pd.DataFrame) -> go.Figure:
    fig = go.Figure()
    if student_summary_term_subset.empty:
        return _base_layout(fig, title="Grade Distribution")
    grades = student_summary_term_subset["term_average"].apply(lambda s: grade_for_score(s)[0])
    counts = grades.value_counts().reindex(GRADE_ORDER, fill_value=0)
    colors = SEQUENTIAL_BLUE if len(SEQUENTIAL_BLUE) >= len(GRADE_ORDER) else SEQUENTIAL_BLUE * 2
    n = len(GRADE_ORDER)
    bar_colors = [colors[int(i * (len(colors) - 1) / (n - 1))] for i in range(n)]
    fig.add_trace(
        go.Bar(
            x=GRADE_ORDER,
            y=counts.values,
            marker_color=bar_colors,
            hovertemplate="Grade %{x}: %{y} students<extra></extra>",
        )
    )
    fig.update_xaxes(title="Grade (based on term average)")
    fig.update_yaxes(title="Students", gridcolor=GRID_COLOR)
    return _base_layout(fig, title="Grade Distribution")


def subject_heatmap_chart(term_assessment_df: pd.DataFrame) -> go.Figure:
    """Student x subject heatmap. Missing/not-assessed cells render blank, never zero."""
    fig = go.Figure()
    assessed = term_assessment_df[term_assessment_df["assessment_status"] == "assessed"]
    if assessed.empty:
        return _base_layout(fig, title="Student-by-Subject Heatmap")
    pivot = assessed.pivot_table(index="matched_display_name", columns="subject", values="final_score")
    pivot = pivot.reindex(sorted(pivot.columns), axis=1)
    fig.add_trace(
        go.Heatmap(
            z=pivot.values,
            x=[_subject_label(c) for c in pivot.columns],
            y=list(pivot.index),
            colorscale="Blues",
            zmin=0,
            zmax=100,
            hoverongaps=False,
            hovertemplate="%{y}<br>%{x}: %{z:.1f}<extra></extra>",
            colorbar=dict(title="Score"),
        )
    )
    fig.update_layout(height=max(300, 24 * len(pivot.index)))
    fig.update_xaxes(tickangle=-35)
    return _base_layout(fig, title="Student-by-Subject Heatmap")


# --------------------------------------------------------------------------------------
# Scatter (Pattern Explorer, Subject Analysis)
# --------------------------------------------------------------------------------------


def scatter_plot(
    df: pd.DataFrame,
    x_col: str,
    y_col: str,
    *,
    name_col: str = "matched_display_name",
    color_col: str | None = None,
    hover_extra_cols: list[str] | None = None,
    x_title: str | None = None,
    y_title: str | None = None,
    show_labels: bool = False,
    show_median_lines: bool = False,
    show_diagonal: bool = False,
    outlier_mask: pd.Series | None = None,
    title: str | None = None,
) -> go.Figure:
    """Generic scatter builder shared by every Pattern Explorer preset and Subject Analysis.

    Every dot is one student (row). `outlier_mask` adds a neutral secondary marker outline --
    never a text label calling the student an "outlier".
    """
    plot_df = df.dropna(subset=[x_col, y_col]).copy()
    hover_extra_cols = hover_extra_cols or []

    if plot_df.empty:
        return _base_layout(go.Figure(), title=title or f"{y_col} vs {x_col}")

    color_map = None
    if color_col == "status":
        color_map = STATUS_COLORS
    elif color_col == "term":
        color_map = TERM_COLORS

    fig = px.scatter(
        plot_df,
        x=x_col,
        y=y_col,
        color=color_col,
        color_discrete_map=color_map,
        color_discrete_sequence=SERIES_COLORS if color_map is None else None,
        text=name_col if show_labels else None,
        hover_data={name_col: True, **{c: True for c in hover_extra_cols}, x_col: ":.1f", y_col: ":.1f"},
        opacity=0.75,
    )
    fig.update_traces(marker=dict(size=11, line=dict(width=1, color="rgba(11,11,11,0.15)")))
    if show_labels:
        fig.update_traces(textposition="top center", textfont=dict(size=9, color=MUTED_TEXT))

    if outlier_mask is not None and outlier_mask.any():
        flagged = plot_df.loc[outlier_mask.reindex(plot_df.index, fill_value=False)]
        if not flagged.empty:
            fig.add_trace(
                go.Scatter(
                    x=flagged[x_col],
                    y=flagged[y_col],
                    mode="markers",
                    marker=dict(size=17, color="rgba(0,0,0,0)", line=dict(width=2, color="#0b0b0b")),
                    name="Unusual score pattern",
                    hoverinfo="skip",
                    showlegend=True,
                )
            )

    if show_median_lines:
        fig.add_hline(y=plot_df[y_col].median(), line_dash="dot", line_color=MUTED_TEXT, annotation_text="class median")
        fig.add_vline(x=plot_df[x_col].median(), line_dash="dot", line_color=MUTED_TEXT, annotation_text="class median")

    if show_diagonal:
        lo = min(plot_df[x_col].min(), plot_df[y_col].min())
        hi = max(plot_df[x_col].max(), plot_df[y_col].max())
        fig.add_shape(type="line", x0=lo, y0=lo, x1=hi, y1=hi, line=dict(color=MUTED_TEXT, dash="dash"))

    fig.update_xaxes(title=x_title or x_col, gridcolor=GRID_COLOR)
    fig.update_yaxes(title=y_title or y_col, gridcolor=GRID_COLOR)
    fig.update_layout(dragmode="select")
    return _base_layout(fig, title=title or f"{y_title or y_col} vs {x_title or x_col}")
