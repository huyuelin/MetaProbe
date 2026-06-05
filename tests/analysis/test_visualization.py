"""Unit tests for analysis/visualization.py."""

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest

from analysis.visualization import (
    plot_metrics_bar,
    plot_certificate_yield,
    plot_audit_validity,
    plot_hardening_curve,
    plot_pear_calibration_matrix,
    generate_all_figures,
)


class TestPlotMetricsBar:
    def test_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_bar.pdf")
            results = [
                {"agent": "A", "stab_sem": 0.85, "sens_sem": 0.70},
                {"agent": "B", "stab_sem": 0.78, "sens_sem": 0.65},
            ]
            plot_metrics_bar(results, "stab_sem", "Test", output)
            assert os.path.exists(output)

    def test_handles_empty_results(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_empty.pdf")
            plot_metrics_bar([], "metric", "Test", output)
            # Should not crash

    def test_metric_not_present(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_missing.pdf")
            results = [{"agent": "A"}]  # no "stab_sem"
            plot_metrics_bar(results, "stab_sem", "Test", output)
            # Should skip (no data)


class TestPlotCertificateYield:
    def test_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_yield.pdf")
            data = {"attempts": 1000, "l4_plus": 850, "l5_plus": 700, "l6": 580}
            plot_certificate_yield(data, output)
            assert os.path.exists(output)

    def test_missing_keys(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_missing.pdf")
            plot_certificate_yield({}, output)
            # Should not crash


class TestPlotAuditValidity:
    def test_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_audit.pdf")
            data = {
                "invariant": {"validity": 0.92, "naturalness": 0.88, "kappa": 0.85},
                "causal": {"validity": 0.87, "naturalness": 0.85, "kappa": 0.82},
            }
            plot_audit_validity(data, output)
            assert os.path.exists(output)


class TestPlotHardeningCurve:
    def test_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_hardening.pdf")
            data = {
                "baseline": {"stability": 0.65, "sensitivity": 0.58, "precision": 0.70},
                "full": {"stability": 0.72, "sensitivity": 0.68, "precision": 0.89},
            }
            plot_hardening_curve(data, output)
            assert os.path.exists(output)


class TestPEARCalibrationMatrix:
    def test_creates_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_pear.pdf")
            matrix = [[50, 5, 3], [7, 45, 8], [2, 3, 40]]
            labels = ["Accept", "Reject", "Unclear"]
            plot_pear_calibration_matrix(matrix, labels, output)
            assert os.path.exists(output)

    def test_zero_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = os.path.join(tmp, "test_zero.pdf")
            matrix = [[0, 0], [0, 0]]
            labels = ["A", "B"]
            plot_pear_calibration_matrix(matrix, labels, output)
            assert os.path.exists(output)


class TestGenerateAllFigures:
    def test_runs_with_mock_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            # Create mock results json
            import json
            results = [
                {"agent": "A", "stab_sem": 0.85, "sens_sem": 0.70},
            ]
            results_path = os.path.join(tmp, "results.json")
            with open(results_path, "w") as f:
                json.dump(results, f)
            generate_all_figures(results_path, tmp)
            # Should create multiple pdf files
            files = [f for f in os.listdir(tmp) if f.endswith(".pdf")]
            assert len(files) > 0
