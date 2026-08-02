from student_analyser.matching import build_student_keys, normalize_name


class TestNormalizeName:
    def test_collapses_whitespace_and_uppercases(self):
        assert normalize_name("  jerome   mensah ") == "JEROME MENSAH"

    def test_standardises_curly_apostrophe(self):
        assert normalize_name("O’Brien") == "O'BRIEN"

    def test_standardises_hyphen_variants(self):
        assert normalize_name("Abdul‐Razak") == "ABDUL-RAZAK"

    def test_removes_harmless_punctuation_but_keeps_token_order(self):
        assert normalize_name("Jerome, Mensah.") == "JEROME MENSAH"

    def test_none_becomes_empty_string(self):
        assert normalize_name(None) == ""


class TestBuildStudentKeys:
    def test_exact_normalised_match_gets_same_key_across_terms(self):
        result = build_student_keys(
            {
                "First Term": ["Jerome Mensah"],
                "Second Term": ["JEROME   MENSAH"],
            }
        )
        key_a = result.key_by_term_name[("First Term", normalize_name("Jerome Mensah"))]
        key_b = result.key_by_term_name[("Second Term", normalize_name("JEROME   MENSAH"))]
        assert key_a == key_b

    def test_similar_but_distinct_names_are_never_auto_merged(self):
        result = build_student_keys(
            {
                "First Term": ["FORDWUO OHENE YEBOAH", "FORDWUO OHENEBA YEBOAH"],
            }
        )
        key_a = result.key_by_term_name[("First Term", normalize_name("FORDWUO OHENE YEBOAH"))]
        key_b = result.key_by_term_name[("First Term", normalize_name("FORDWUO OHENEBA YEBOAH"))]
        assert key_a != key_b

    def test_similar_names_are_surfaced_as_fuzzy_suggestions(self):
        result = build_student_keys(
            {
                "First Term": ["FORDWUO OHENE YEBOAH", "FORDWUO OHENEBA YEBOAH"],
            }
        )
        assert len(result.suggestions) >= 1
        suggestion = result.suggestions[0]
        assert suggestion.similarity >= 82.0

    def test_clearly_different_names_produce_no_suggestion(self):
        result = build_student_keys(
            {
                "First Term": ["ADA LOVELACE", "ISAAC NEWTON"],
            }
        )
        assert result.suggestions == []

    def test_display_name_preserves_first_seen_original_text(self):
        result = build_student_keys({"First Term": ["  Jerome   Mensah  "]})
        key = result.key_by_term_name[("First Term", normalize_name("Jerome Mensah"))]
        assert result.display_name_by_key[key] == "  Jerome   Mensah  "
