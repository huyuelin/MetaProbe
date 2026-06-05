"""Tests for analysis/gen_visibility.py (Appendix Table 16)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.gen_visibility import (
    run_gen_visibility,
    format_gen_visibility_table,
    save_results,
    _paper_fixture_table16,
    _compute_protocol,
)


class TestRunGenVisibility:
    def test_demo_returns_dict_with_keys(self):
        result = run_gen_visibility(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_four_rows(self):
        result = run_gen_visibility(allow_demo=True)
        assert len(result["rows"]) == 4

    def test_demo_protocol_names(self):
        result = run_gen_visibility(allow_demo=True)
        names = [r["protocol"] for r in result["rows"]]
        assert "Hidden generated tests" in names
        assert "Visible generated tests" in names

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_gen_visibility(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_four_rows(self):
        result = run_gen_visibility(use_paper_fixtures=True)
        assert len(result["rows"]) == 4

    def test_paper_fixtures_protocol_names(self):
        result = run_gen_visibility(use_paper_fixtures=True)
        names = [r["protocol"] for r in result["rows"]]
        assert "Hidden generated tests" in names

    def test_stability_reasonable(self):
        result = run_gen_visibility(allow_demo=True)
        for row in result["rows"]:
            v = row["stability"]
            assert 0.0 <= v <= 100.0

    def test_sensitivity_reasonable(self):
        result = run_gen_visibility(allow_demo=True)
        for row in result["rows"]:
            v = row["sensitivity"]
            assert 0.0 <= v <= 100.0

    def test_real_data_mode(self):
        data_path = Path(__file__).parent.parent.parent / "data" / "gen_visibility_records.json"
        if data_path.exists():
            result = run_gen_visibility()
            assert "rows" in result
            assert len(result["rows"]) == 4


class TestFormatGenVisibilityTable:
    def test_demo_returns_string(self):
        result = run_gen_visibility(allow_demo=True)
        table = format_gen_visibility_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_gen_visibility(use_paper_fixtures=True)
        table = format_gen_visibility_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable16:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table16()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table16()
        rows = result["rows"]
        assert abs(rows[0]["stability"] - 63.8) < 0.1
        assert abs(rows[1]["sensitivity"] - 41.8) < 0.1


class TestComputeProtocol:
    def test_hidden(self):
        records = [
            {"semok": True, "stale": False, "distractor_error": False, "causal": True},
            {"semok": True, "stale": False, "distractor_error": False, "causal": True},
        ]
        metrics = _compute_protocol(records, "hidden")
        assert "stability" in metrics
        assert "sensitivity" in metrics
        assert "stale" in metrics
        assert "distractor" in metrics

    def test_stability_computation(self):
        records = [
            {"semok": True, "stale": False, "distractor_error": False, "causal": True},
            {"semok": False, "stale": False, "distractor_error": False, "causal": True},
        ]
        metrics = _compute_protocol(records, "hidden")
        assert metrics["stability"] == 50.0  # 1/2 * 100

    def test_sensitivity_computation(self):
        records = [
            {"semok": True, "stale": False, "distractor_error": False, "causal": True},
            {"semok": False, "stale": False, "distractor_error": False, "causal": True},
            {"semok": True, "stale": False, "distractor_error": False, "causal": False},
        ]
        metrics = _compute_protocol(records, "hidden")
        # causal records: 2, semok: 1, sensitivity = 1/2 * 100 = 50.0
        assert metrics["sensitivity"] == 50.0
