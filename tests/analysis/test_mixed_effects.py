"""Unit tests for analysis/mixed_effects.py."""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import numpy as np
import pytest

from analysis.mixed_effects import run_mixed_effects, format_mixed_table, run_bootstrap_mixed_effects


def _make_synthetic_data(n=500, seed=42):
    """Generate synthetic data with known odds ratios."""
    rng = np.random.default_rng(seed)
    repos = ['rA', 'rB', 'rC', 'rD', 'rE']
    data = []
    for i in range(n):
        repo = repos[i % len(repos)]
        x1 = rng.normal(0, 1)
        x2 = rng.normal(0, 1)
        logit_p = -0.5 + 0.8 * x1 - 0.3 * x2
        p = 1 / (1 + np.exp(-logit_p))
        y = int(rng.random() < p)
        data.append({
            'outcome': y,
            'predictor_A': x1,
            'predictor_B': x2,
            'repository': repo,
        })
    return data


class TestRunMixedEffects:
    def test_basic(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A', 'predictor_B'])
        assert result['outcome'] == 'outcome'
        assert 'predictor_A' in result['predictors']
        assert 'predictor_B' in result['predictors']

    def test_odds_ratios_reasonable(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A', 'predictor_B'])
        # True ORs: exp(0.8)=2.23, exp(-0.3)=0.74
        or_a = result['predictors']['predictor_A']['odds_ratio']
        or_b = result['predictors']['predictor_B']['odds_ratio']
        assert 1.5 < or_a < 3.5, f"OR_A={or_a} outside expected range"
        assert 0.5 < or_b < 0.95, f"OR_B={or_b} outside expected range"

    def test_p_values(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A', 'predictor_B'])
        p_a = result['predictors']['predictor_A']['p_value']
        p_b = result['predictors']['predictor_B']['p_value']
        assert p_a < 0.05, "Predictor A should be significant"
        assert p_b < 0.05, "Predictor B should be significant"

    def test_aic_present(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A'])
        assert 'AIC' in result
        assert result['AIC'] > 0

    def test_r2_range(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A', 'predictor_B'])
        r2 = result['marginal_R2']
        assert 0.0 <= r2 <= 1.0, f"R2={r2} outside [0,1]"

    def test_missing_column_raises(self):
        data = _make_synthetic_data()
        with pytest.raises(ValueError, match="Missing columns"):
            run_mixed_effects(data, 'outcome', ['nonexistent_predictor'])

    def test_small_data_raises(self):
        data = _make_synthetic_data(n=5)
        with pytest.raises(ValueError, match="Too few observations"):
            run_mixed_effects(data, 'outcome', ['predictor_A'])

    def test_format_table(self):
        data = _make_synthetic_data()
        result = run_mixed_effects(data, 'outcome', ['predictor_A', 'predictor_B'])
        table = format_mixed_table(result)
        assert 'Odds Ratio' in table
        assert 'predictor_A' in table


class TestBootstrap:
    def test_bootstrap_runs(self):
        data = _make_synthetic_data(n=200)
        result = run_bootstrap_mixed_effects(
            data, 'outcome', ['predictor_A'], n_bootstrap=50, seed=42
        )
        assert 'predictors' in result
        assert 'predictor_A' in result['predictors']

    def test_bootstrap_ci_reasonable(self):
        data = _make_synthetic_data(n=500)
        result = run_bootstrap_mixed_effects(
            data, 'outcome', ['predictor_A'], n_bootstrap=100, seed=42
        )
        ci = result['predictors']['predictor_A']['ci']
        assert ci[0] < ci[1], "CI lower should be less than upper"
        assert 1.0 < ci[0] and ci[1] < 5.0, f"CI={ci} outside reasonable range"
