"""Tests for analysis/cer_robustness.py (Appendix Table 12)."""

import json
import sys
from pathlib import Path
from unittest import mock

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.cer_robustness import (
    run_cer_robustness,
    format_cer_robustness_table,
    save_results,
    _paper_fixture_table12,
    _generate_synthetic_cer_robustness_data,
)


# ---------------------------------------------------------------------------
# Paper fixture tests
# ---------------------------------------------------------------------------

class TestPaperFixtureTable12:
    def test_returns_correct_structure(self):
        result = _paper_fixture_table12()
        assert "rows" in result
        assert len(result["rows"]) == 6

    def test_values_match_paper(self):
        result = _paper_fixture_table12()
        # First row: tau +/- 0.05
        r0 = result["rows"][0]
        assert r0["stability_shift_pp"] == 0.8
        assert r0["sensitivity_shift_pp"] == 1.1
        assert abs(r0["stale_precision"] - 0.918) < 0.001
        assert abs(r0["rank_tau"] - 0.93) < 0.001

    def test_last_row_is_file_granularity(self):
        result = _paper_fixture_table12()
        last = result["rows"][-1]
        assert "file" in last["perturbation"].lower()
        assert last["stability_shift_pp"] == 4.9

    def test_has_fixture_warning(self):
        result = _paper_fixture_table12()
        assert "_fixture_warning" in result


class TestRunCerRobustnessPaperFixture:
    def test_use_paper_fixtures_returns_fixtures(self):
        result = run_cer_robustness(use_paper_fixtures=True)
        assert "caption" in result
        assert len(result["rows"]) == 6


# ---------------------------------------------------------------------------
# Demo mode tests
# ---------------------------------------------------------------------------

class TestRunCerRobustnessDemo:
    def test_demo_returns_dict(self):
        result = run_cer_robustness(allow_demo=True)
        assert "rows" in result
        assert len(result["rows"]) == 6

    def test_demo_values_numeric(self):
        result = run_cer_robustness(allow_demo=True)
        for row in result["rows"]:
            assert isinstance(row["stability_shift_pp"], (int, float))
            assert isinstance(row["sensitivity_shift_pp"], (int, float))


# ---------------------------------------------------------------------------
# Real mode tests (fast-fail)
# ---------------------------------------------------------------------------

class TestRunCerRobustnessReal:
    def test_fast_fail_no_data_file(self):
        """Real mode must raise FileNotFoundError when data file missing."""
        with pytest.raises(FileNotFoundError):
            run_cer_robustness(
                data_dir="/nonexistent_dir",
                use_paper_fixtures=False,
                allow_demo=False,
            )

    def test_with_valid_data(self, tmp_path):
        """Real mode works with valid data file."""
        records = _generate_synthetic_cer_robustness_data(n=100)
        data_dir = tmp_path / "data"
        data_dir.mkdir()
        with open(data_dir / "cer_robustness.json", "w") as f:
            json.dump(records, f)

        result = run_cer_robustness(
            data_dir=str(data_dir),
            use_paper_fixtures=False,
            allow_demo=False,
        )
        assert "rows" in result
        assert len(result["rows"]) == 6


# ---------------------------------------------------------------------------
# Format tests
# ---------------------------------------------------------------------------

class TestFormatCerRobustnessTable:
    def test_returns_string(self):
        result = _paper_fixture_table12()
        table = format_cer_robustness_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_contains_perturbation_names(self):
        result = _paper_fixture_table12()
        table = format_cer_robustness_table(result)
        assert "tau +/- 0.05" in table
        assert "file granularity only" in table

    def test_has_caption_and_label(self):
        result = _paper_fixture_table12()
        table = format_cer_robustness_table(result)
        assert r"\caption" in table
        assert r"\label" in table


# ---------------------------------------------------------------------------
# Save results tests
# ---------------------------------------------------------------------------

class TestSaveResults:
    def test_creates_file(self, tmp_path):
        result = _paper_fixture_table12()
        out = tmp_path / "test_output.json"
        save_results(result, str(out))
        assert out.exists()
        with open(out) as f:
            loaded = json.load(f)
        assert "rows" in loaded


# ---------------------------------------------------------------------------
# Synthetic data generation tests
# ---------------------------------------------------------------------------

class TestGenerateSyntheticCerRobustnessData:
    def test_returns_list(self):
        records = _generate_synthetic_cer_robustness_data(n=10)
        assert isinstance(records, list)
        assert len(records) == 10

    def test_has_required_fields(self):
        records = _generate_synthetic_cer_robustness_data(n=10)
        required = ["cer_score", "human_label", "is_stale"]
        for r in records:
            for field in required:
                assert field in r, "Missing field: {}".format(field)

    def test_deterministic(self):
        """Same seed should give same results."""
        r1 = _generate_synthetic_cer_robustness_data(n=10)
        r2 = _generate_synthetic_cer_robustness_data(n=10)
        assert r1 == r2
