"""Tests for analysis/cer_ablation.py (Appendix Table 19)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.cer_ablation import (
    run_cer_ablation,
    format_cer_ablation_table,
    save_results,
    _paper_fixture_table19,
    _generate_synthetic_cer_data,
)


# ---------------------------------------------------------------------------
# Paper fixture tests
# ---------------------------------------------------------------------------

class TestPaperFixtureTable19:
    def test_returns_dict_with_keys(self):
        result = _paper_fixture_table19()
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_returns_nine_rows(self):
        result = _paper_fixture_table19()
        assert len(result["rows"]) == 9

    def test_variant_names(self):
        result = _paper_fixture_table19()
        names = [r["variant"] for r in result["rows"]]
        assert "Full calibrated" in names
        assert "Witness-only" in names
        assert "Random region" in names

    def test_precision_in_range(self):
        result = _paper_fixture_table19()
        for row in result["rows"]:
            assert 0.0 <= row["precision"] <= 1.0

    def test_recall_in_range(self):
        result = _paper_fixture_table19()
        for row in result["rows"]:
            assert 0.0 <= row["recall"] <= 1.0

    def test_full_calibrated_has_zero_shift(self):
        result = _paper_fixture_table19()
        assert result["rows"][0]["stability_shift"] == 0.0

    def test_has_fixture_warning(self):
        result = _paper_fixture_table19()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table19()
        rows = result["rows"]
        # Full calibrated
        assert abs(rows[0]["precision"] - 0.908) < 0.001
        assert abs(rows[0]["recall"] - 0.784) < 0.001
        # Witness-only (much weaker)
        assert rows[2]["precision"] < rows[0]["precision"]
        # Random region (worst)
        assert rows[-1]["precision"] < 0.3


class TestRunCerAblationPaperFixture:
    def test_use_paper_fixtures_returns_fixtures(self):
        result = run_cer_ablation(use_paper_fixtures=True)
        assert "caption" in result
        assert len(result["rows"]) == 9


# ---------------------------------------------------------------------------
# Demo mode tests
# ---------------------------------------------------------------------------

class TestRunCerAblationDemo:
    def test_demo_returns_dict(self):
        result = run_cer_ablation(allow_demo=True)
        assert "rows" in result
        assert len(result["rows"]) == 9

    def test_demo_values_numeric(self):
        result = run_cer_ablation(allow_demo=True)
        for row in result["rows"]:
            assert isinstance(row["precision"], (int, float))
            assert isinstance(row["recall"], (int, float))


# ---------------------------------------------------------------------------
# Real mode tests (fast-fail)
# ---------------------------------------------------------------------------

class TestRunCerAblationReal:
    def test_fast_fail_no_data_file(self):
        """Real mode must raise FileNotFoundError when data file missing."""
        with pytest.raises(FileNotFoundError):
            run_cer_ablation(
                data_dir="/nonexistent_dir",
                use_paper_fixtures=False,
                allow_demo=False,
            )

    def test_with_valid_data(self, tmp_path):
        """Real mode works with valid data file."""
        records = _generate_synthetic_cer_data(n=100)
        data_file = tmp_path / "cer_ablation.json"
        with open(data_file, "w") as f:
            json.dump(records, f)

        result = run_cer_ablation(
            data_dir=str(tmp_path),
            use_paper_fixtures=False,
            allow_demo=False,
        )
        assert "rows" in result
        assert len(result["rows"]) == 9


# ---------------------------------------------------------------------------
# Format tests
# ---------------------------------------------------------------------------

class TestFormatCerAblationTable:
    def test_returns_string(self):
        result = _paper_fixture_table19()
        table = format_cer_ablation_table(result)
        assert isinstance(table, str)
        assert r"\begin{table*}" in table
        assert r"\end{table*}" in table


# ---------------------------------------------------------------------------
# Synthetic data generation tests
# ---------------------------------------------------------------------------

class TestGenerateSyntheticCerData:
    def test_returns_list(self):
        records = _generate_synthetic_cer_data(n=10)
        assert isinstance(records, list)
        assert len(records) == 10

    def test_has_required_fields(self):
        records = _generate_synthetic_cer_data(n=10)
        required = ["features", "cer_score", "human_label"]
        for r in records:
            for field in required:
                assert field in r, "Missing field: {}".format(field)

    def test_deterministic(self):
        """Same seed should give same results."""
        r1 = _generate_synthetic_cer_data(n=10)
        r2 = _generate_synthetic_cer_data(n=10)
        assert r1 == r2
