"""Tests for analysis/pear_unclear.py (Appendix Table 14)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.pear_unclear import (
    run_pear_unclear,
    format_pear_unclear_table,
    save_results,
    _paper_fixture_table14,
    _compute_treatment,
)


class TestRunPearUnclear:
    def test_demo_returns_dict_with_keys(self):
        result = run_pear_unclear(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_three_rows(self):
        result = run_pear_unclear(allow_demo=True)
        assert len(result["rows"]) == 3

    def test_demo_treatment_names(self):
        result = run_pear_unclear(allow_demo=True)
        names = [r["treatment"] for r in result["rows"]]
        assert "Validity-weighted" in names
        assert "Unclear as bad" in names
        assert "Unclear as accept" in names

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_pear_unclear(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_three_rows(self):
        result = run_pear_unclear(use_paper_fixtures=True)
        assert len(result["rows"]) == 3

    def test_paper_fixtures_treatment_names(self):
        result = run_pear_unclear(use_paper_fixtures=True)
        names = [r["treatment"] for r in result["rows"]]
        assert "Validity-weighted" in names

    def test_stability_reasonable(self):
        result = run_pear_unclear(allow_demo=True)
        for row in result["rows"]:
            v = row["stability"]
            assert 0.0 <= v <= 100.0

    def test_sensitivity_reasonable(self):
        result = run_pear_unclear(allow_demo=True)
        for row in result["rows"]:
            v = row["sensitivity"]
            assert 0.0 <= v <= 100.0

    def test_max_shift_non_negative(self):
        result = run_pear_unclear(allow_demo=True)
        for row in result["rows"]:
            v = row["max_shift"]
            assert v >= 0.0

    def test_real_data_mode(self):
        # This test passes if data/pear_unclear_records.json exists
        data_path = Path(__file__).parent.parent.parent / "data" / "pear_unclear_records.json"
        if data_path.exists():
            result = run_pear_unclear()
            assert "rows" in result
            assert len(result["rows"]) == 3


class TestFormatPearUnclearTable:
    def test_demo_returns_string(self):
        result = run_pear_unclear(allow_demo=True)
        table = format_pear_unclear_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_pear_unclear(use_paper_fixtures=True)
        table = format_pear_unclear_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable14:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table14()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table14()
        rows = result["rows"]
        # Validity-weighted row
        assert abs(rows[0]["stability"] - 63.8) < 0.1
        assert abs(rows[0]["sensitivity"] - 35.6) < 0.1
        # Max shift for first row = 0.0
        assert rows[0]["max_shift"] == 0.0


class TestComputeTreatment:
    def test_validity_weighted(self):
        records = [
            {"region_consistent": True, "test_pass": True, "pear_label": "accept", "distractor_edit": False, "causal": True, "stale": False},
            {"region_consistent": False, "test_pass": True, "pear_label": "bad", "distractor_edit": True, "causal": True, "stale": False},
            {"region_consistent": True, "test_pass": True, "pear_label": "unclear", "distractor_edit": False, "causal": True, "stale": False},
        ]
        metrics = _compute_treatment(records, "validity_weighted")
        assert "stability" in metrics
        assert "sensitivity" in metrics
        assert "stale" in metrics
        assert "distractor" in metrics

    def test_unclear_as_bad(self):
        records = [
            {"region_consistent": True, "test_pass": True, "pear_label": "unclear", "distractor_edit": False, "causal": True, "stale": False},
        ]
        metrics = _compute_treatment(records, "unclear_as_bad")
        # unclear counted as bad, so distractor = 0/1 * 100 = 0.0 (distractor_edit is False)
        assert metrics["distractor"] == 0.0

    def test_unclear_as_accept(self):
        records = [
            {"region_consistent": False, "test_pass": True, "pear_label": "unclear", "distractor_edit": False, "causal": True, "stale": False},
        ]
        metrics = _compute_treatment(records, "unclear_as_accept")
        # unclear counted as accept, so stability = 100.0 (test_pass AND AltAccept)
        assert metrics["stability"] == 100.0
