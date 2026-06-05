"""Tests for analysis/hardening_loo.py (Appendix Table 17)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.hardening_loo import (
    run_hardening_loo,
    format_hardening_loo_table,
    save_results,
    _paper_fixture_table17,
    _compute_loo,
)


class TestRunHardeningLoo:
    def test_demo_returns_dict_with_keys(self):
        result = run_hardening_loo(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_six_rows(self):
        result = run_hardening_loo(allow_demo=True)
        assert len(result["rows"]) == 6

    def test_demo_variant_names(self):
        result = run_hardening_loo(allow_demo=True)
        names = [r["variant"] for r in result["rows"]]
        assert "Full" in names
        assert "Full minus coverage retrieval" in names

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_hardening_loo(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_six_rows(self):
        result = run_hardening_loo(use_paper_fixtures=True)
        assert len(result["rows"]) == 6

    def test_paper_fixtures_variant_names(self):
        result = run_hardening_loo(use_paper_fixtures=True)
        names = [r["variant"] for r in result["rows"]]
        assert "Full" in names

    def test_stability_reasonable(self):
        result = run_hardening_loo(allow_demo=True)
        for row in result["rows"]:
            v = row["stability"]
            assert 0.0 <= v <= 100.0

    def test_sensitivity_reasonable(self):
        result = run_hardening_loo(allow_demo=True)
        for row in result["rows"]:
            v = row["sensitivity"]
            assert 0.0 <= v <= 100.0

    def test_full_is_first(self):
        result = run_hardening_loo(allow_demo=True)
        assert result["rows"][0]["variant"] == "Full"
        assert result["rows"][0]["main_loss"] == "none"

    def test_real_data_mode(self):
        data_path = Path(__file__).parent.parent.parent / "data" / "hardening_loo_records.json"
        if data_path.exists():
            result = run_hardening_loo()
            assert "rows" in result
            assert len(result["rows"]) == 6


class TestFormatHardeningLooTable:
    def test_demo_returns_string(self):
        result = run_hardening_loo(allow_demo=True)
        table = format_hardening_loo_table(result)
        assert isinstance(table, str)
        assert r"\begin{table*}" in table
        assert r"\end{table*}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_hardening_loo(use_paper_fixtures=True)
        table = format_hardening_loo_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable17:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table17()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table17()
        rows = result["rows"]
        assert abs(rows[0]["stability"] - 70.4) < 0.1
        assert abs(rows[0]["sensitivity"] - 43.8) < 0.1
        assert abs(rows[0]["distractor"] - 5.9) < 0.1


class TestComputeLoo:
    def test_full(self):
        records = [
            {"stability": 70.4, "sensitivity": 43.8, "distractor_error": 5.9},
            {"stability": 70.1, "sensitivity": 44.2, "distractor_error": 5.8},
        ]
        metrics = _compute_loo(records, None)
        assert abs(metrics["stability"] - 70.25) < 0.1
        assert abs(metrics["sensitivity"] - 44.0) < 0.1

    def test_ablated(self):
        records = [
            {"stability": 67.3, "sensitivity": 41.6, "distractor_error": 6.7},
        ]
        metrics = _compute_loo(records, "coverage")
        assert abs(metrics["stability"] - 67.3) < 0.1
        assert abs(metrics["sensitivity"] - 41.6) < 0.1

    def test_empty_records_raises(self):
        with pytest.raises(ValueError):
            _compute_loo([], "coverage")
