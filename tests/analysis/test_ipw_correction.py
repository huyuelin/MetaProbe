"""Tests for analysis/ipw_correction.py (Appendix Table 15)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.ipw_correction import (
    run_ipw_correction,
    format_ipw_table,
    save_results,
    _paper_fixture_table15,
    _generate_synthetic_ipw_data,
)


# ---------------------------------------------------------------------------
# Paper fixture tests
# ---------------------------------------------------------------------------

class TestPaperFixtureTable15:
    def test_returns_dict_with_keys(self):
        result = _paper_fixture_table15()
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_returns_four_rows(self):
        result = _paper_fixture_table15()
        assert len(result["rows"]) == 4

    def test_metric_names(self):
        result = _paper_fixture_table15()
        names = [r["metric"] for r in result["rows"]]
        assert "Stability" in names
        assert "Sensitivity" in names
        assert "Stale rate" in names
        assert "Distractor error" in names

    def test_l4_values_reasonable(self):
        result = _paper_fixture_table15()
        for row in result["rows"]:
            assert 0.0 <= row["l4"] <= 100.0

    def test_ipw_values_reasonable(self):
        result = _paper_fixture_table15()
        for row in result["rows"]:
            assert 0.0 <= row["ipw"] <= 100.0

    def test_shift_small(self):
        result = _paper_fixture_table15()
        for row in result["rows"]:
            assert abs(row["shift"]) <= 2.0

    def test_values_match_paper(self):
        result = _paper_fixture_table15()
        rows = result["rows"]
        assert abs(rows[0]["l4"] - 63.8) < 0.1
        assert abs(rows[0]["ipw"] - 63.1) < 0.1
        assert abs(rows[0]["shift"] - (-0.7)) < 0.1

    def test_has_fixture_warning(self):
        result = _paper_fixture_table15()
        assert "_fixture_warning" in result


class TestRunIpwCorrectionPaperFixture:
    def test_use_paper_fixtures_returns_fixtures(self):
        result = run_ipw_correction(use_paper_fixtures=True)
        assert "caption" in result
        assert len(result["rows"]) == 4


# ---------------------------------------------------------------------------
# Demo mode tests
# ---------------------------------------------------------------------------

class TestRunIpwCorrectionDemo:
    def test_demo_returns_dict(self):
        result = run_ipw_correction(allow_demo=True)
        assert "caption" in result
        assert "rows" in result

    def test_demo_returns_four_rows(self):
        result = run_ipw_correction(allow_demo=True)
        assert len(result["rows"]) == 4

    def test_demo_values_numeric(self):
        result = run_ipw_correction(allow_demo=True)
        for row in result["rows"]:
            assert isinstance(row["l4"], (int, float))
            assert isinstance(row["ipw"], (int, float))
            assert isinstance(row["shift"], (int, float))


# ---------------------------------------------------------------------------
# Real mode tests (fast-fail)
# ---------------------------------------------------------------------------

class TestRunIpwCorrectionReal:
    def test_fast_fail_no_data_file(self):
        """Real mode must raise FileNotFoundError when data file missing."""
        with pytest.raises(FileNotFoundError):
            run_ipw_correction(
                data_dir="/nonexistent_dir",
                use_paper_fixtures=False,
                allow_demo=False,
            )

    def test_with_valid_data(self, tmp_path):
        """Real mode works with valid data file."""
        # Generate synthetic data
        records = _generate_synthetic_ipw_data(n=100)
        data_file = tmp_path / "ipw_correction.json"
        with open(data_file, "w") as f:
            json.dump(records, f)

        result = run_ipw_correction(
            data_dir=str(tmp_path),
            use_paper_fixtures=False,
            allow_demo=False,
        )
        assert "rows" in result
        assert len(result["rows"]) == 4


# ---------------------------------------------------------------------------
# Format tests
# ---------------------------------------------------------------------------

class TestFormatIpwTable:
    def test_returns_string(self):
        result = _paper_fixture_table15()
        table = format_ipw_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table

    def test_contains_metric_names(self):
        result = _paper_fixture_table15()
        table = format_ipw_table(result)
        assert "Stability" in table


# ---------------------------------------------------------------------------
# Synthetic data generation tests
# ---------------------------------------------------------------------------

class TestGenerateSyntheticIpwData:
    def test_returns_list(self):
        records = _generate_synthetic_ipw_data(n=10)
        assert isinstance(records, list)
        assert len(records) == 10

    def test_has_required_fields(self):
        records = _generate_synthetic_ipw_data(n=10)
        required = ["l4plus", "semok", "sensitivity", "stale",
                     "distractor_error", "task_difficulty",
                     "witness_patch_size", "issue_length"]
        for r in records:
            for field in required:
                assert field in r, "Missing field: {}".format(field)

    def test_deterministic(self):
        """Same seed should give same results."""
        r1 = _generate_synthetic_ipw_data(n=10)
        r2 = _generate_synthetic_ipw_data(n=10)
        assert r1 == r2
