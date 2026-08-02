from student_analyser.scoring import (
    RawMarks,
    classify_completeness,
    compute_ca_score,
    compute_exam_component,
    compute_final_score,
    excel_round,
    grade_for_score,
    score_subject,
)


class TestExcelRound:
    def test_half_rounds_up_away_from_zero(self):
        assert excel_round(2.5) == 3
        assert excel_round(0.5) == 1
        assert excel_round(1.5) == 2  # would also be 2 under banker's rounding
        assert excel_round(45.5) == 46

    def test_negative_half_rounds_away_from_zero(self):
        assert excel_round(-2.5) == -3
        assert excel_round(-0.5) == -1

    def test_non_half_values(self):
        assert excel_round(2.4) == 2
        assert excel_round(2.6) == 3


class TestCaAndFinalScore:
    def test_ca_score_formula(self):
        # (80*0.30 + 25 + 18 + 19) / 2 = 86 / 2 = 43
        assert compute_ca_score(80, 25, 18, 19) == 43

    def test_ca_score_hits_half_boundary_and_rounds_up(self):
        # (100*0.30 + 30 + 20 + 11) / 2 = 91 / 2 = 45.5 -> 46
        assert compute_ca_score(100, 30, 20, 11) == 46

    def test_exam_component_is_half_exam_score(self):
        assert compute_exam_component(70) == 35

    def test_final_score_is_ca_plus_exam_component(self):
        ca = compute_ca_score(80, 25, 18, 19)  # 43
        exam_component = compute_exam_component(70)  # 35
        assert compute_final_score(ca, exam_component) == 78


class TestGradeThresholds:
    def test_every_boundary(self):
        cases = [
            (100, "A+", "Excellent"),
            (84.5, "A+", "Excellent"),
            (84.4, "A", "Very Good"),
            (79.5, "A", "Very Good"),
            (79.4, "B+", "Good"),
            (74.5, "B+", "Good"),
            (74.4, "B", "High Average"),
            (69.5, "B", "High Average"),
            (69.4, "C+", "Average"),
            (64.5, "C+", "Average"),
            (64.4, "C", "Low Average"),
            (59.5, "C", "Low Average"),
            (59.4, "D", "Pass"),
            (54.5, "D", "Pass"),
            (54.4, "E", "Weak Pass"),
            (49.5, "E", "Weak Pass"),
            (49.4, "F", "Low"),
            (0, "F", "Low"),
        ]
        for score, expected_grade, expected_description in cases:
            grade, description = grade_for_score(score)
            assert (grade, description) == (expected_grade, expected_description), score


class TestCompleteness:
    def test_all_blank_is_not_assessed(self):
        marks = RawMarks(None, None, None, None, None)
        assert classify_completeness(marks) == "not_assessed"

    def test_one_blank_is_incomplete(self):
        marks = RawMarks(80, 25, 18, None, 70)
        assert classify_completeness(marks) == "incomplete"

    def test_all_present_is_assessed(self):
        marks = RawMarks(80, 25, 18, 19, 70)
        assert classify_completeness(marks) == "assessed"


class TestScoreSubject:
    def test_not_assessed_leaves_everything_null(self):
        result = score_subject(RawMarks(None, None, None, None, None))
        assert result.assessment_status == "not_assessed"
        assert result.ca_score is None
        assert result.exam_component is None
        assert result.final_score is None
        assert result.grade is None

    def test_incomplete_leaves_scores_null_not_zero(self):
        # Missing project_work: must NOT be silently treated as a 0 in the CA calculation.
        result = score_subject(RawMarks(80, 25, 18, None, 70))
        assert result.assessment_status == "incomplete"
        assert result.ca_score is None
        assert result.final_score is None

    def test_assessed_computes_full_pipeline(self):
        result = score_subject(RawMarks(80, 25, 18, 19, 70))
        assert result.assessment_status == "assessed"
        assert result.ca_score == 43
        assert result.exam_component == 35
        assert result.final_score == 78
        assert result.grade == "B+"
