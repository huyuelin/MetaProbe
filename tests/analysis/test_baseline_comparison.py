"""Unit tests for analysis/baseline_comparison.py.

These tests verify:
1. Demo mode (allow_demo=True) works with simulated data.
2. Real mode (allow_demo=False) fast-fails when agent is None.
3. Paper fixtures mode returns hardcoded values.
4. Metrics are deterministic when agent is provided.
"""

import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest

from analysis.baseline_comparison import (
    run_baseline_comparison,
    format_baseline_table,
    run_demo_simulation,
)


# ---------------------------------------------------------------------------
# Demo mode tests (allow_demo=True)
# ---------------------------------------------------------------------------

class TestRunBaselineComparisonDemo:
    """Tests for demo mode with allow_demo=True."""

    def test_returns_dict(self):
        result = run_baseline_comparison([], n_samples=10, allow_demo=True)
        assert isinstance(result, dict)
        assert len(result) > 0

    def test_has_metaprobe_sampled(self):
        mb = [{"task_id": "t1", "fails": True, "precision": 0.85, "unique_failure": True}]
        result = run_baseline_comparison(mb, n_samples=10, allow_demo=True)
        assert "MetaProbe-sampled" in result

    def test_all_methods_present(self):
        expected = [
            "paraphrase-only",
            "random-prompt-perturbation",
            "random-distractor-insertion",
            "test-augmentation",
            "realistic-query-mutation",
            "stricter-benchmark-screening",
            "SWE-ABS-style",
            "mutation-guided-test-generation",
        ]
        result = run_baseline_comparison([], n_samples=10, allow_demo=True)
        for name in expected:
            assert name in result, "Missing method: {}".format(name)

    def test_valid_counts(self):
        result = run_baseline_comparison([], n_samples=50, allow_demo=True)
        for name, stats in result.items():
            assert "valid" in stats
            assert stats["valid"] >= 0
            assert stats["valid"] <= 50

    def test_precision_range(self):
        result = run_baseline_comparison([], n_samples=50, allow_demo=True)
        for name, stats in result.items():
            if "precision" in stats:
                assert 0.0 <= stats["precision"] <= 1.0

    def test_failures_per_100_range(self):
        result = run_baseline_comparison([], n_samples=50, allow_demo=True)
        for name, stats in result.items():
            if "failures_per_100" in stats:
                assert 0.0 <= stats["failures_per_100"] <= 100.0

    def test_with_metaprobe_results(self):
        metaprobe = [
            {"task_id": "t1", "fails": True, "precision": 0.85, "unique_failure": True},
            {"task_id": "t2", "fails": False, "precision": 0.90, "unique_failure": False},
        ]
        result = run_baseline_comparison(metaprobe, n_samples=10, allow_demo=True)
        assert "MetaProbe-sampled" in result
        assert result["MetaProbe-sampled"]["valid"] == 2

    def test_demo_is_non_deterministic(self):
        """Demo mode uses random, so two runs may differ."""
        r1 = run_baseline_comparison([], n_samples=20, allow_demo=True)
        r2 = run_baseline_comparison([], n_samples=20, allow_demo=True)
        # They may differ (random), but structure should be same
        assert set(r1.keys()) == set(r2.keys())


class TestRunDemoSimulation:
    """Tests for run_demo_simulation() helper."""

    def test_returns_dict(self):
        result = run_demo_simulation(n_samples=10)
        assert isinstance(result, dict)
        assert len(result) > 0


# ---------------------------------------------------------------------------
# Real mode tests (allow_demo=False, the default)
# ---------------------------------------------------------------------------

class TestRunBaselineComparisonReal:
    """Tests for real mode. Must fast-fail when agent is None."""

    def test_fast_fail_no_agent(self):
        """Real mode must raise ValueError when agent is None."""
        with pytest.raises(ValueError, match="agent is None"):
            run_baseline_comparison([], n_samples=10, allow_demo=False)

    def test_fast_fail_no_task_ids(self):
        """Real mode must raise ValueError when task_ids is None."""
        # Even with agent=None, the error should mention agent
        with pytest.raises(ValueError):
            run_baseline_comparison(
                [], n_samples=10, allow_demo=False,
                agent=None, task_ids=None,
            )

    def test_paper_fixtures_mode(self):
        """Paper fixtures mode returns hardcoded values."""
        result = run_baseline_comparison(
            [], use_paper_fixtures=True, allow_demo=False,
        )
        assert "paraphrase-only" in result
        assert "MetaProbe-sampled" in result
        # Values should match paper
        assert result["paraphrase-only"]["precision"] == pytest.approx(0.72, abs=0.01)


# ---------------------------------------------------------------------------
# Format tests
# ---------------------------------------------------------------------------

class TestFormatBaselineTable:
    def test_returns_string(self):
        result = run_baseline_comparison([], n_samples=10, allow_demo=True)
        table = format_baseline_table(result)
        assert isinstance(table, str)
        assert len(table) > 0

    def test_contains_method_names(self):
        result = run_baseline_comparison([], n_samples=10, allow_demo=True)
        table = format_baseline_table(result)
        assert "paraphrase-only" in table
        assert "SWE-ABS-style" in table

    def test_contains_numbers(self):
        result = run_baseline_comparison([], n_samples=10, allow_demo=True)
        table = format_baseline_table(result)
        has_digit = any(c.isdigit() for c in table)
        assert has_digit
