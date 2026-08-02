"""Robust, explainable pattern/outlier flags (Section 12).

Deterministic, cautious, and explainable: prefers Median Absolute Deviation (MAD) when the
class has enough valid observations, falls back to the IQR rule otherwise, and never flags
anything when the sample is too small or every value is identical. Labels are neutral --
never "outlier" in teacher-facing text -- and every flag carries a plain-language explanation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from student_analyser.config import (
    IQR_MULTIPLIER,
    MAD_CONSTANT,
    MAD_MIN_SAMPLE_SIZE,
    ROBUST_Z_FLAG_THRESHOLD,
)

MIN_SAMPLE_FOR_OUTLIER_DETECTION = 4

FLAG_LABELS = {
    "unusual_average": "Unusual score pattern",
    "large_ca_exam_gap": "Large CA-exam difference",
    "marked_improvement": "Marked improvement",
    "marked_decline": "Marked decline",
    "uneven_profile": "Uneven subject profile",
}


def robust_outlier_mask(values: pd.Series, *, min_sample: int = MIN_SAMPLE_FOR_OUTLIER_DETECTION):
    """Flag univariate outliers using MAD (preferred) or IQR (fallback).

    Returns (is_outlier: bool Series, direction: 'low'/'high'/'' Series, method: str) all aligned
    to `values.index`. Never flags anything when the valid sample is too small or has zero spread.
    """
    valid = values.dropna()
    n = len(valid)
    false_mask = pd.Series(False, index=values.index)
    empty_direction = pd.Series("", index=values.index)

    if n < min_sample:
        return false_mask, empty_direction, "insufficient_sample"

    median = valid.median()
    mad = (valid - median).abs().median()

    if n >= MAD_MIN_SAMPLE_SIZE and mad > 0:
        scale = mad * MAD_CONSTANT
        z = (values - median) / scale
        is_outlier = (z.abs() > ROBUST_Z_FLAG_THRESHOLD).fillna(False)
        direction = z.apply(lambda v: "high" if pd.notna(v) and v > 0 else ("low" if pd.notna(v) and v < 0 else ""))
        return is_outlier, direction.where(is_outlier, ""), "MAD"

    q1, q3 = valid.quantile(0.25), valid.quantile(0.75)
    iqr = q3 - q1
    if iqr == 0:
        return false_mask, empty_direction, "IQR_zero_spread"

    lower, upper = q1 - IQR_MULTIPLIER * iqr, q3 + IQR_MULTIPLIER * iqr
    is_outlier = ((values < lower) | (values > upper)).fillna(False)
    direction = values.apply(lambda v: "high" if pd.notna(v) and v > upper else ("low" if pd.notna(v) and v < lower else ""))
    return is_outlier, direction.where(is_outlier, ""), "IQR"


def _term_level_flags(subset: pd.DataFrame) -> list[dict]:
    """Average, CA-exam gap, and variability flags for one term's assessed students."""
    flags: list[dict] = []
    if subset.empty:
        return flags

    median_average = subset["term_average"].median()
    avg_outlier, avg_direction, _ = robust_outlier_mask(subset["term_average"])
    for idx in subset.index[avg_outlier]:
        row = subset.loc[idx]
        direction = avg_direction.loc[idx]
        flags.append(
            {
                "student_key": row["student_key"],
                "matched_display_name": row["matched_display_name"],
                "term": row["term"],
                "flag": FLAG_LABELS["unusual_average"],
                "metric": "term_average",
                "metric_value": row["term_average"],
                "explanation": (
                    f"{row['matched_display_name']}'s term average ({row['term_average']:.1f}) is "
                    f"unusually {direction} compared with the rest of the class (class median "
                    f"{median_average:.1f})."
                ),
            }
        )

    gap_abs = subset["ca_minus_exam_gap"].abs()
    gap_outlier, gap_direction, _ = robust_outlier_mask(gap_abs)
    for idx in subset.index[gap_outlier & (gap_direction == "high")]:
        row = subset.loc[idx]
        higher_component = "continuous assessment" if row["ca_minus_exam_gap"] > 0 else "examination"
        flags.append(
            {
                "student_key": row["student_key"],
                "matched_display_name": row["matched_display_name"],
                "term": row["term"],
                "flag": FLAG_LABELS["large_ca_exam_gap"],
                "metric": "ca_minus_exam_gap",
                "metric_value": row["ca_minus_exam_gap"],
                "explanation": (
                    f"{row['matched_display_name']}'s {higher_component} score is much higher than "
                    f"their other component (CA average {row['ca_average']:.1f} vs examination average "
                    f"{row['exam_average']:.1f}, both on a 0-100 scale)."
                ),
            }
        )

    variability_outlier, variability_direction, _ = robust_outlier_mask(subset["variability"])
    for idx in subset.index[variability_outlier & (variability_direction == "high")]:
        row = subset.loc[idx]
        flags.append(
            {
                "student_key": row["student_key"],
                "matched_display_name": row["matched_display_name"],
                "term": row["term"],
                "flag": FLAG_LABELS["uneven_profile"],
                "metric": "variability",
                "metric_value": row["variability"],
                "explanation": (
                    f"{row['matched_display_name']}'s scores vary a lot between subjects (spread of "
                    f"{row['variability']:.1f} points), unlike most classmates whose subject scores are "
                    "more consistent with each other."
                ),
            }
        )

    return flags


def _change_flags(overview: pd.DataFrame) -> list[dict]:
    """Marked improvement/decline flags across the matched population (cross-term, not per-term)."""
    flags: list[dict] = []
    if overview.empty:
        return flags
    change_outlier, change_direction, _ = robust_outlier_mask(overview["change"])
    for idx in overview.index[change_outlier]:
        row = overview.loc[idx]
        direction = change_direction.loc[idx]
        flag_key = "marked_improvement" if direction == "high" else "marked_decline"
        verb = "improved" if direction == "high" else "declined"
        flags.append(
            {
                "student_key": row["student_key"],
                "matched_display_name": row["matched_display_name"],
                "term": row["latest_term"],
                "flag": FLAG_LABELS[flag_key],
                "metric": "change_from_earliest_to_latest",
                "metric_value": row["change"],
                "explanation": (
                    f"{row['matched_display_name']}'s average {verb} by {abs(row['change']):.1f} points "
                    f"from {row['earliest_term']} ({row['earliest_average']:.1f}) to {row['latest_term']} "
                    f"({row['latest_average']:.1f}), a noticeably bigger shift than most classmates."
                ),
            }
        )
    return flags


def compute_pattern_flags(student_summary: pd.DataFrame, overview: pd.DataFrame, term: str | None = None) -> pd.DataFrame:
    """Build the full pattern-flag table.

    If `term` is given, includes average/gap/variability flags for that term plus change flags
    for students whose latest available term is that term. If `term` is None, includes every
    term-level flag across all terms plus every change flag (used for exports).
    """
    columns = ["student_key", "matched_display_name", "term", "flag", "metric", "metric_value", "explanation"]
    all_flags: list[dict] = []

    if term is None:
        for t in sorted(student_summary["term"].unique()) if not student_summary.empty else []:
            all_flags.extend(_term_level_flags(student_summary[student_summary["term"] == t]))
        all_flags.extend(_change_flags(overview))
    else:
        all_flags.extend(_term_level_flags(student_summary[student_summary["term"] == term]))
        if not overview.empty:
            latest_term_students = overview[overview["latest_term"] == term]
            all_flags.extend(_change_flags(latest_term_students))

    if not all_flags:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(all_flags, columns=columns)


def robust_bivariate_distance(x: pd.Series, y: pd.Series) -> pd.Series:
    """Robust standardised distance from the class centre for a scatter plot's two axes.

    Secondary visual flag only (Section 12): "not a diagnosis". Falls back to all-zero distance
    (no flags) when either axis has too small or too constant a sample to standardise robustly.
    """
    def _robust_z(series: pd.Series) -> pd.Series:
        valid = series.dropna()
        if len(valid) < MIN_SAMPLE_FOR_OUTLIER_DETECTION:
            return pd.Series(0.0, index=series.index)
        median = valid.median()
        mad = (valid - median).abs().median()
        if mad > 0:
            scale = mad * MAD_CONSTANT
        else:
            q1, q3 = valid.quantile(0.25), valid.quantile(0.75)
            iqr = q3 - q1
            if iqr == 0:
                return pd.Series(0.0, index=series.index)
            scale = iqr
        return ((series - median) / scale).fillna(0.0)

    zx = _robust_z(x)
    zy = _robust_z(y)
    return np.sqrt(zx**2 + zy**2)


def flag_bivariate_outliers(x: pd.Series, y: pd.Series, *, threshold: float = ROBUST_Z_FLAG_THRESHOLD) -> pd.Series:
    distance = robust_bivariate_distance(x, y)
    return distance > threshold
