"""Tests for analysis/checker_utility.py (Appendix Table 20)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.checker_utility import (
    run_checker_utility,
    format_checker_utility_table,
    save_results,
    _paper_fixture_table20,
    _run_checker_analysis,
)


class TestRunCheckerUtility:
    def test_demo_returns_dict_with_keys(self):
        result = run_checker_utility(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_six_rows(self):
        result = run_checker_utility(allow_demo=True)
        assert len(result["rows"]) == 6

    def test_demo_layer_names(self):
        result = run_checker_utility(allow_demo=True)
        names = [r["layer"] for r in result["rows"]]
        assert "JSON schema validation" in names
        assert "Hash/replay checker" in names
        assert "Lean trace obligations" in names

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_checker_utility(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_six_rows(self):
        result = run_checker_utility(use_paper_fixtures=True)
        assert len(result["rows"]) == 6

    def test_paper_fixtures_layer_names(self):
        result = run_checker_utility(use_paper_fixtures=True)
        names = [r["layer"] for r in result["rows"]]
        assert "JSON schema validation" in names

    def test_caught_non_negative(self):
        result = run_checker_utility(allow_demo=True)
        for row in result["rows"]:
            assert row["caught"] >= 0

    def test_examples_not_empty(self):
        result = run_checker_utility(allow_demo=True)
        for row in result["rows"]:
            assert isinstance(row["example"], str)
            assert len(row["example"]) > 0

    def test_real_data_mode(self):
        data_path = Path(__file__).parent.parent.parent / "data" / "checker_utility_records.json"
        if data_path.exists():
            result = run_checker_utility()
            assert "rows" in result
            assert len(result["rows"]) == 6


class TestFormatCheckerUtilityTable:
    def test_demo_returns_string(self):
        result = run_checker_utility(allow_demo=True)
        table = format_checker_utility_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_checker_utility(use_paper_fixtures=True)
        table = format_checker_utility_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable20:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table20()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table20()
        rows = result["rows"]
        # JSON schema validation
        assert rows[0]["caught"] == 47
        # Hash/replay checker
        assert rows[1]["caught"] == 31
        # MRSpec obligation checker
        assert rows[2]["caught"] == 26
        # Metric analyzer tests
        assert rows[3]["caught"] == 9
        # Lean trace obligations
        assert rows[4]["caught"] == 7
        # Reproducibility CI
        assert rows[5]["caught"] == 14


class TestRunCheckerAnalysis:
    def test_basic(self):
        records = [
            {"checker_layer": "JSON schema validation", "issue_description": "missing flag"},
            {"checker_layer": "JSON schema validation", "issue_description": "bad type"},
            {"checker_layer": "Hash/replay checker", "issue_description": "stale trace"},
        ]
        rows = _run_checker_analysis(records)
        # Returns all 6 layers (some with caught=0)
        assert len(rows) == 6
        assert rows[0]["layer"] == "JSON schema validation"
        assert rows[0]["caught"] == 2

    def test_empty_returns_empty(self):
        rows = _run_checker_analysis([])
        assert rows == []

    def test_none_layer_skipped(self):
        records = [
            {"checker_layer": None, "issue_description": "should be skipped"},
            {"checker_layer": "Lean trace obligations", "issue_description": "monotonicity"},
        ]
        rows = _run_checker_analysis(records)
        # Only "Lean trace obligations" should appear
        names = [r["layer"] for r in rows]
        assert None not in names
        assert "Lean trace obligations" in names
