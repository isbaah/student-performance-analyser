import pandas as pd
import pytest

from student_analyser.outliers import (
    FLAG_LABELS,
    compute_pattern_flags,
    flag_bivariate_outliers,
    robust_bivariate_distance,
    robust_outlier_mask,
)


class TestRobustOutlierMask:
    def test_no_false_outlier_when_all_values_equal(self):
        values = pd.Series([70.0] * 10)
        is_outlier, direction, method = robust_outlier_mask(values)
        assert not is_outlier.any()
        assert (direction == "").all()

    def test_insufficient_sample_flags_nothing(self):
        values = pd.Series([10.0, 90.0])  # n=2, below MIN_SAMPLE_FOR_OUTLIER_DETECTION
        is_outlier, _direction, method = robust_outlier_mask(values)
        assert not is_outlier.any()
        assert method == "insufficient_sample"

    def test_mad_detects_a_clear_low_outlier(self):
        values = pd.Series([70, 71, 69, 72, 70, 71, 69, 70, 5])  # n=9 -> MAD path, one clear low value
        is_outlier, direction, method = robust_outlier_mask(values)
        assert method == "MAD"
        assert is_outlier.iloc[-1]
        assert direction.iloc[-1] == "low"
        assert not is_outlier.iloc[:-1].any()

    def test_iqr_fallback_for_small_but_sufficient_sample(self):
        values = pd.Series([70, 71, 69, 72, 5])  # n=5: >= MIN_SAMPLE, < MAD_MIN_SAMPLE_SIZE -> IQR
        _is_outlier, _direction, method = robust_outlier_mask(values)
        assert method == "IQR"

    def test_nan_values_are_never_flagged(self):
        values = pd.Series([70, 71, 69, 72, 70, 71, 69, 70, None])
        is_outlier, _direction, _method = robust_outlier_mask(values)
        assert not is_outlier.iloc[-1]


class TestPatternFlagsAreTeacherFriendly:
    def test_flag_labels_never_use_the_word_outlier(self):
        for label in FLAG_LABELS.values():
            assert "outlier" not in label.lower()

    def test_compute_pattern_flags_empty_when_class_too_small(self):
        summary = pd.DataFrame(
            {
                "student_key": ["S1", "S2"],
                "matched_display_name": ["A", "B"],
                "term": ["First Term", "First Term"],
                "term_average": [80.0, 40.0],
                "ca_average": [80.0, 40.0],
                "exam_average": [80.0, 40.0],
                "ca_minus_exam_gap": [0.0, 0.0],
                "variability": [5.0, 5.0],
            }
        )
        overview = pd.DataFrame(columns=["student_key", "matched_display_name", "change", "earliest_term", "latest_term", "earliest_average", "latest_average"])
        flags = compute_pattern_flags(summary, overview, term="First Term")
        assert flags.empty

    def test_compute_pattern_flags_finds_unusual_average(self):
        n = 10
        summary = pd.DataFrame(
            {
                "student_key": [f"S{i}" for i in range(n)],
                "matched_display_name": [f"Student {i}" for i in range(n)],
                "term": ["First Term"] * n,
                # Small natural variation among the rest of the class (not exact ties), plus one
                # clear low value -- realistic MAD behaviour, unlike an artificially tied sample.
                "term_average": [68.0, 72.0, 70.0, 71.0, 69.0, 73.0, 70.0, 69.0, 71.0, 5.0],
                "ca_average": [70.0] * n,
                "exam_average": [70.0] * n,
                "ca_minus_exam_gap": [0.0] * n,
                "variability": [5.0] * n,
            }
        )
        overview = pd.DataFrame(columns=["student_key", "matched_display_name", "change", "earliest_term", "latest_term", "earliest_average", "latest_average"])
        flags = compute_pattern_flags(summary, overview, term="First Term")
        unusual = flags[flags["flag"] == FLAG_LABELS["unusual_average"]]
        assert len(unusual) == 1
        assert unusual.iloc[0]["student_key"] == "S9"
        assert "explanation" in unusual.columns
        assert unusual.iloc[0]["explanation"]  # non-empty, teacher-readable


class TestBivariateDistance:
    def test_small_sample_returns_zero_distance(self):
        x = pd.Series([1.0, 2.0])
        y = pd.Series([1.0, 2.0])
        distance = robust_bivariate_distance(x, y)
        assert (distance == 0).all()

    def test_flag_bivariate_outliers_returns_boolean_series(self):
        x = pd.Series([70, 71, 69, 72, 70, 71, 69, 70, 5, 71])
        y = pd.Series([70, 71, 69, 72, 70, 71, 69, 70, 5, 71])
        flags = flag_bivariate_outliers(x, y)
        assert flags.dtype == bool
        assert flags.iloc[8]  # the (5,5) point should stand out from the (70ish,70ish) cluster
