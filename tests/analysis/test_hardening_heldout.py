"""Tests for analysis/hardening_heldout.py (Appendix Table 18)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.hardening_heldout import (
    run_hardening_heldout,
    format_hardening_heldout_table,
    save_results,
    _paper_fixture_table18,
    _compute_split,
)


class TestRunHardeningHeldout:
    def test_demo_returns_dict_with_keys(self):
        result = run_hardening_heldout(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_nine_rows(self):
        result = run_hardening_heldout(allow_demo=True)
        assert len(result["rows"]) == 9

    def test_demo_split_names(self):
        result = run_hardening_heldout(allow_demo=True)
        names = [r["split"] for r in result["rows"]]
        assert any("held-out" in n.lower() for n in names)
        assert any("BugsInPy" in n or "bugsinpy" in n.lower() for n in names)

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_hardening_heldout(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_nine_rows(self):
        result = run_hardening_heldout(use_paper_fixtures=True)
        assert len(result["rows"]) == 9

    def test_baseline_reasonable(self):
        result = run_hardening_heldout(allow_demo=True)
        for row in result["rows"]:
            assert 0.0 <= row["baseline"] <= 100.0

    def test_full_reasonable(self):
        result = run_hardening_heldout(allow_demo=True)
        for row in result["rows"]:
            assert 0.0 <= row["full"] <= 100.0

    def test_gain_non_negative(self):
        result = run_hardening_heldout(allow_demo=True)
        for row in result["rows"]:
            assert row["gain"] >= 0.0

    def test_real_data_mode(self):
        data_path = Path(__file__).parent.parent.parent / "data" / "hardening_heldout_records.json"
        if data_path.exists():
            result = run_hardening_heldout()
            assert "rows" in result
            assert len(result["rows"]) == 9


class TestFormatHardeningHeldoutTable:
    def test_demo_returns_string(self):
        result = run_hardening_heldout(allow_demo=True)
        table = format_hardening_heldout_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_hardening_heldout(use_paper_fixtures=True)
        table = format_hardening_heldout_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable18:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table18()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table18()
        rows = result["rows"]
        assert abs(rows[0]["baseline"] - 60.8) < 0.1
        assert abs(rows[0]["full"] - 68.7) < 0.1
        assert abs(rows[0]["gain"] - 7.9) < 0.1


class TestComputeSplit:
    def test_basic(self):
        records = [
            {"baseline": 60.8, "full": 68.7},
            {"baseline": 61.2, "full": 69.1},
        ]
        metrics = _compute_split(records, "test_split")
        assert "baseline" in metrics
        assert "full" in metrics
        assert "gain" in metrics

    def test_gain_computation(self):
        records = [
            {"baseline": 60.0, "full": 70.0},
        ]
        metrics = _compute_split(records, "test_split")
        assert abs(metrics["gain"] - 10.0) < 0.1

    def test_empty_records_raises(self):
        with pytest.raises(ValueError):
            _compute_split([], "test_split")
