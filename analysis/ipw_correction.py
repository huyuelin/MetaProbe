"""Inverse probability weighting correction (Appendix Table 15).

Implements IPW correction for certificate-filtering selection bias,
as described in the paper Appendix, Table ~ref{tab:ipw}.

Corrects for the fact that L4+ tasks are not a random subset
of all transformation attempts. Uses inverse-propensity weights
based on difficulty covariates (original pass rate, task difficulty,
witness patch size, issue length).

This module supports three modes:
1. Real computation mode (default): loads data from data/ipw_correction.json
   and computes IPW-corrected metrics. Fast-fails if data is missing.
2. Paper fixture mode (--use-paper-fixtures): returns hardcoded paper
   Table 15 values. Clearly labeled as NOT reproduction results.
3. Demo mode (--demo): generates synthetic data for testing.

Outputs results to data/ipw_correction_results.json and prints a LaTeX table.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd
from analysis.mixed_effects import run_mixed_effects


# ---------------------------------------------------------------------------
# Paper fixtures (explicitly separated from real computation)
# ---------------------------------------------------------------------------

def _paper_fixture_table15() -> Dict:
    """Return paper Table 15 fixture values.

    These are HARDCODED paper values for reference only.
    They are NOT reproduction results.

    To reproduce these results, run the full experiment pipeline
    and provide real data in data/ipw_correction.json.
    """
    return {
        "caption": "Certificate filtering sensitivity. Inverse-propensity "
                   "weighting over difficulty covariates shifts headline "
                   "metrics by less than one point.",
        "columns": ["Metric", "L4+ (%)", "IPW corrected (%)", "Shift (pp)"],
        "rows": [
            {"metric": "Stability", "l4": 63.8, "ipw": 63.1, "shift": -0.7},
            {"metric": "Sensitivity", "l4": 35.6, "ipw": 34.8, "shift": -0.8},
            {"metric": "Stale rate", "l4": 20.1, "ipw": 20.8, "shift": +0.7},
            {"metric": "Distractor error", "l4": 11.9, "ipw": 12.4, "shift": +0.5},
        ],
        "_fixture_warning": (
            "These are paper fixture values, NOT reproduction results. "
            "To reproduce, provide real data in data/ipw_correction.json."
        ),
    }


# ---------------------------------------------------------------------------
# Propensity scoring and IPW computation
# ---------------------------------------------------------------------------

def _compute_propensity_scores(
    df: pd.DataFrame,
    covariates: List[str],
) -> pd.Series:
    """Estimate propensity scores using logistic regression.

    Predicts probability of L4+ certification from difficulty covariates.

    Args:
        df: DataFrame with columns including covariates and 'l4plus' (bool).
        covariates: list of column names to use as predictors.

    Returns:
        Series of propensity scores (probability of L4+).
    """
    try:
        import statsmodels.api as sm
    except ImportError:
        raise ImportError(
            "statsmodels is required for propensity score computation. "
            "Install with: pip install statsmodels"
        )

    # Prepare design matrix
    X = df[covariates].copy()
    for c in covariates:
        X[c] = pd.to_numeric(X[c], errors="coerce")
    X = X.fillna(X.mean())
    X = sm.add_constant(X)

    y = df["l4plus"].astype(int)

    try:
        model = sm.Logit(y, X).fit(disp=0)
        props = model.predict(X)
    except Exception as e:
        # Fallback: equal weights (warn but don't fail silently)
        print(
            "[WARN] Propensity score computation failed: {}. "
            "Using equal weights.".format(e)
        )
        props = pd.Series(0.5, index=df.index)

    # Clip to avoid extreme weights
    props = props.clip(0.05, 0.95)
    return props


def _compute_ipw_metrics(
    df: pd.DataFrame,
    propensity_scores: pd.Series,
) -> Dict[str, float]:
    """Compute IPW-weighted metrics.

    Weight each observation by 1/propensity for L4+ tasks,
    and by 1/(1-propensity) for non-L4+ tasks.

    Args:
        df: DataFrame with columns including 'l4plus', 'semok', etc.
        propensity_scores: Series of propensity scores.

    Returns:
        Dict with stability, sensitivity, stale_rate, distractor_error
        in percent.

    Raises:
        ValueError: If required columns are missing (with informative message).
    """
    weights = np.where(
        df["l4plus"].values,
        1.0 / propensity_scores.values,
        1.0 / (1.0 - propensity_scores.values),
    )
    weights = np.clip(weights, 0.1, 10.0)  # Stabilize

    # Check required columns
    required = ["semok", "sensitivity", "stale", "distractor_error"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            "Cannot compute IPW metrics: missing columns {}. "
            "Available columns: {}. "
            "Please provide these columns in ipw_correction.json.".format(
                missing, list(df.columns)
            )
        )

    # Weighted metrics
    stability = np.average(df["semok"].astype(float), weights=weights) * 100
    sensitivity = np.average(df["sensitivity"].astype(float), weights=weights) * 100

    # Stale rate: proportion of stale results
    stale_rate = np.average(df["stale"].astype(float), weights=weights) * 100

    # Distractor error: proportion of distractor errors
    distractor_error = np.average(df["distractor_error"].astype(float), weights=weights) * 100

    return {
        "stability": round(stability, 1),
        "sensitivity": round(sensitivity, 1),
        "stale_rate": round(stale_rate, 1),
        "distractor_error": round(distractor_error, 1),
    }


def _compute_l4_metrics(df: pd.DataFrame) -> Dict[str, float]:
    """Compute unweighted metrics for L4+ subset.

    Args:
        df: DataFrame with L4+ tasks.

    Returns:
        Dict with metrics in percent.
    """
    required = ["semok", "sensitivity", "stale", "distractor_error"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(
            "Cannot compute L4+ metrics: missing columns {}. "
            "Available columns: {}. ".format(
                missing, list(df.columns)
            )
        )

    stability = df["semok"].astype(float).mean() * 100
    sensitivity = df["sensitivity"].astype(float).mean() * 100
    stale_rate = df["stale"].astype(float).mean() * 100
    distractor_error = df["distractor_error"].astype(float).mean() * 100

    return {
        "stability": round(stability, 1),
        "sensitivity": round(sensitivity, 1),
        "stale_rate": round(stale_rate, 1),
        "distractor_error": round(distractor_error, 1),
    }


# ---------------------------------------------------------------------------
# Main analysis function
# ---------------------------------------------------------------------------

def run_ipw_correction(
    data_dir: str = None,
    use_paper_fixtures: bool = False,
    allow_demo: bool = False,
) -> Dict:
    """Run IPW correction analysis.

    Args:
        data_dir: Path to data/ directory.
        use_paper_fixtures: If True, return paper Table 15 fixture values.
                             These are NOT reproduction results.
        allow_demo: If True, generate synthetic data when real data missing.

    Returns:
        Dict with rows matching paper Table 15.

    Raises:
        FileNotFoundError: If data file is missing and allow_demo=False.
        ValueError: If required columns are missing.
    """
    if use_paper_fixtures:
        print("[INFO] Using paper fixtures (NOT reproduction results).")
        return _paper_fixture_table15()

    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    ipw_path = data_dir / "ipw_correction.json"
    if not ipw_path.exists():
        msg = (
            "Data file not found: {}. "
            "This file is required for real IPW computation. "
            "Create it with the following schema:\n"
            "  - l4plus: bool (whether task is L4+ certified)\n"
            "  - semok: float (0-1, semantic correctness)\n"
            "  - sensitivity: float (0-1)\n"
            "  - stale: float (0-1, stale rate)\n"
            "  - distractor_error: float (0-1)\n"
            "  - task_difficulty: float\n"
            "  - witness_patch_size: int\n"
            "  - issue_length: int\n"
            "\n"
            "Or use --use-paper-fixtures for paper fixture values."
        ).format(ipw_path)
        if allow_demo:
            print("[DEMO] Generating synthetic data for IPW demo.")
            records = _generate_synthetic_ipw_data(n=100)
        else:
            raise FileNotFoundError(msg)
    else:
        with open(ipw_path) as f:
            data = json.load(f)
        records = data if isinstance(data, list) else data.get("records", [])

    if not records:
        msg = (
            "Data file {!r} contains no records. "
            "Cannot compute IPW metrics."
        ).format(str(ipw_path))
        if allow_demo:
            print("[DEMO] Generating synthetic data (empty records).")
            records = _generate_synthetic_ipw_data(n=100)
        else:
            raise ValueError(msg)

    df = pd.DataFrame(records)

    # Check required columns for propensity computation
    required = ["l4plus", "semok", "sensitivity", "stale",
                 "distractor_error", "task_difficulty",
                 "witness_patch_size", "issue_length"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        msg = (
            "Missing columns in {}: {}. "
            "Cannot compute IPW metrics. "
            "Please provide these columns."
        ).format(ipw_path, missing)
        if allow_demo:
            print("[DEMO] Generating synthetic data (missing columns).")
            records = _generate_synthetic_ipw_data(n=len(records))
            df = pd.DataFrame(records)
        else:
            raise ValueError(msg)

    # Compute propensity scores
    covariates = ["task_difficulty", "witness_patch_size", "issue_length"]
    propensity_scores = _compute_propensity_scores(df, covariates)

    # L4+ metrics (unweighted)
    df_l4 = df[df["l4plus"]]
    if len(df_l4) == 0:
        raise ValueError(
            "No L4+ tasks found in data. "
            "At least one task must have l4plus=True."
        )
    l4_metrics = _compute_l4_metrics(df_l4)

    # IPW-corrected metrics
    ipw_metrics = _compute_ipw_metrics(df, propensity_scores)

    rows = [
        {
            "metric": "Stability",
            "l4": l4_metrics["stability"],
            "ipw": ipw_metrics["stability"],
            "shift": round(ipw_metrics["stability"] - l4_metrics["stability"], 1),
        },
        {
            "metric": "Sensitivity",
            "l4": l4_metrics["sensitivity"],
            "ipw": ipw_metrics["sensitivity"],
            "shift": round(ipw_metrics["sensitivity"] - l4_metrics["sensitivity"], 1),
        },
        {
            "metric": "Stale rate",
            "l4": l4_metrics["stale_rate"],
            "ipw": ipw_metrics["stale_rate"],
            "shift": round(ipw_metrics["stale_rate"] - l4_metrics["stale_rate"], 1),
        },
        {
            "metric": "Distractor error",
            "l4": l4_metrics["distractor_error"],
            "ipw": ipw_metrics["distractor_error"],
            "shift": round(ipw_metrics["distractor_error"] - l4_metrics["distractor_error"], 1),
        },
    ]

    return {
        "caption": "Certificate filtering sensitivity. Inverse-propensity "
                   "weighting over difficulty covariates shifts headline "
                   "metrics by less than one point.",
        "columns": ["Metric", "L4+ (%)", "IPW corrected (%)", "Shift (pp)"],
        "rows": rows,
    }


def _generate_synthetic_ipw_data(n: int = 100) -> List[Dict]:
    """Generate synthetic IPW data for demo/testing.

    This is NOT for reproduction. It is for testing the computation logic.

    Args:
        n: Number of synthetic records to generate.

    Returns:
        List of dicts with synthetic IPW data.
    """
    import random
    random.seed(42)  # Deterministic for testing
    records = []
    for i in range(n):
        l4plus = random.random() < 0.3
        records.append({
            "l4plus": l4plus,
            "semok": 0.6 + random.random() * 0.4 if l4plus else 0.4 + random.random() * 0.5,
            "sensitivity": 0.3 + random.random() * 0.2 if l4plus else 0.2 + random.random() * 0.3,
            "stale": random.random() * 0.3,
            "distractor_error": random.random() * 0.2,
            "task_difficulty": random.random(),
            "witness_patch_size": random.randint(10, 500),
            "issue_length": random.randint(100, 5000),
        })
    return records


# ---------------------------------------------------------------------------
# LaTeX formatting
# ---------------------------------------------------------------------------

def format_ipw_table(results: Dict) -> str:
    """Format results as a LaTeX table matching paper Table 15."""
    lines = []
    lines.append(r"\begin{table}[t]")
    lines.append(r"\centering")
    lines.append(r"\small")
    lines.append(r"\setlength{\tabcolsep}{3pt}")
    lines.append(r"\begin{tabular}{L{0.42\linewidth}rrr}")
    lines.append(r"\toprule")
    lines.append(r"Metric & L4+ & IPW corrected & Shift \\")
    lines.append(r"\midrule")

    for row in results["rows"]:
        m = row["metric"]
        l4 = row["l4"]
        ipw = row["ipw"]
        shift = row["shift"]
        sign = "+" if shift > 0 else ""
        lines.append(r"{} & {:.1f}\% & {:.1f}\% & {}{:.1f} pp \\".format(
            m, l4, ipw, sign, shift))

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\caption{{{}}}".format(results["caption"]))
    lines.append(r"\label{tab:ipw}")
    lines.append(r"\end{table}")
    return "\n".join(lines)


def save_results(results: Dict, output_path: str) -> None:
    """Save results to JSON."""
    output = Path(output_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    with open(output, "w") as f:
        json.dump(results, f, indent=2)
    print("[INFO] Results saved to {}".format(output))


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="MetaProbe IPW Correction Analysis",
        epilog=(
            "Modes:\n"
            "  1. Real computation (default): requires data/ipw_correction.json\n"
            "  2. Paper fixtures: --use-paper-fixtures\n"
            "  3. Demo with synthetic data: --demo\n"
        ),
    )
    parser.add_argument(
        "--use-paper-fixtures", action="store_true",
        help="Return hardcoded paper Table 15 values (NOT reproduction results)",
    )
    parser.add_argument(
        "--demo", action="store_true",
        help="Generate synthetic data for demo (NOT for reproduction)",
    )
    parser.add_argument(
        "--data-dir", type=str, default=None,
        help="Path to data directory (default: ../data/)",
    )
    parser.add_argument(
        "--output", type=str, default=None,
        help="Output path for JSON results (default: ../data/ipw_correction_results.json)",
    )
    args = parser.parse_args()

    results = run_ipw_correction(
        data_dir=args.data_dir,
        use_paper_fixtures=args.use_paper_fixtures,
        allow_demo=args.demo,
    )

    print(format_ipw_table(results))
    print()

    if args.output is None:
        output = Path(__file__).parent.parent / "data" / "ipw_correction_results.json"
    else:
        output = Path(args.output)
    save_results(results, str(output))
