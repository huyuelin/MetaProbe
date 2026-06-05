"""Tests for analysis/artifact_usability.py (Appendix Table 22)."""

import json
import sys
from pathlib import Path

import pytest
import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent.parent))
from analysis.artifact_usability import (
    run_artifact_usability,
    format_artifact_usability_table,
    save_results,
    _paper_fixture_table22,
    _run_usability_study,
)


class TestRunArtifactUsability:
    def test_demo_returns_dict_with_keys(self):
        result = run_artifact_usability(allow_demo=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_demo_returns_six_rows(self):
        result = run_artifact_usability(allow_demo=True)
        assert len(result["rows"]) == 6

    def test_demo_task_names(self):
        result = run_artifact_usability(allow_demo=True)
        names = [r["task"] for r in result["rows"]]
        assert "Install Open-Lite" in names
        assert "Add simple paraphrase MRSpec" in names

    def test_paper_fixtures_returns_dict_with_keys(self):
        result = run_artifact_usability(use_paper_fixtures=True)
        assert "caption" in result
        assert "columns" in result
        assert "rows" in result

    def test_paper_fixtures_returns_six_rows(self):
        result = run_artifact_usability(use_paper_fixtures=True)
        assert len(result["rows"]) == 6

    def test_paper_fixtures_task_names(self):
        result = run_artifact_usability(use_paper_fixtures=True)
        names = [r["task"] for r in result["rows"]]
        assert "Install Open-Lite" in names

    def test_success_rate_reasonable(self):
        result = run_artifact_usability(allow_demo=True)
        for row in result["rows"]:
            assert 0.0 <= row["success"] <= 100.0

    def test_median_time_positive(self):
        result = run_artifact_usability(allow_demo=True)
        for row in result["rows"]:
            assert row["median_min"] > 0

    def test_real_data_mode(self):
        data_path = Path(__file__).parent.parent.parent / "data" / "artifact_usability_records.json"
        if data_path.exists():
            result = run_artifact_usability()
            assert "rows" in result
            assert len(result["rows"]) == 6


class TestFormatArtifactUsabilityTable:
    def test_demo_returns_string(self):
        result = run_artifact_usability(allow_demo=True)
        table = format_artifact_usability_table(result)
        assert isinstance(table, str)
        assert r"\begin{table}" in table
        assert r"\end{table}" in table

    def test_paper_fixtures_returns_string(self):
        result = run_artifact_usability(use_paper_fixtures=True)
        table = format_artifact_usability_table(result)
        assert isinstance(table, str)


class TestPaperFixtureTable22:
    def test_fixture_warning_present(self):
        result = _paper_fixture_table22()
        assert "_fixture_warning" in result

    def test_values_match_paper(self):
        result = _paper_fixture_table22()
        rows = result["rows"]
        # Install Open-Lite
        assert rows[0]["success"] == 100
        assert rows[0]["median_min"] == 18
        # Verify a certificate
        assert rows[1]["success"] == 100
        assert rows[1]["median_min"] == 6
        # Add simple paraphrase MRSpec (only 67% success)
        assert rows[5]["success"] == 67
        assert rows[5]["median_min"] == 51


class TestRunUsabilityStudy:
    def test_basic(self):
        records = [
            {"task": "Install Open-Lite", "user_id": "user_0", "success": True, "time_min": 18.0},
            {"task": "Install Open-Lite", "user_id": "user_1", "success": True, "time_min": 20.0},
            {"task": "Install Open-Lite", "user_id": "user_2", "success": True, "time_min": 16.0},
        ]
        rows = _run_usability_study(records)
        assert len(rows) == 1
        assert rows[0]["task"] == "Install Open-Lite"
        assert rows[0]["success"] == 100.0
        assert rows[0]["median_min"] == 18.0

    def test_partial_success(self):
        records = [
            {"task": "Add simple paraphrase MRSpec", "user_id": "user_0", "success": True, "time_min": 45.0},
            {"task": "Add simple paraphrase MRSpec", "user_id": "user_1", "success": False, "time_min": 60.0},
            {"task": "Add simple paraphrase MRSpec", "user_id": "user_2", "success": True, "time_min": 50.0},
        ]
        rows = _run_usability_study(records)
        assert len(rows) == 1
        assert rows[0]["success"] == pytest.approx(66.7, abs=0.1)
        assert rows[0]["median_min"] == 50.0  # median of [45.0, 50.0] (NaN is excluded)

    def test_empty_returns_empty(self):
        rows = _run_usability_study([])
        assert rows == []
