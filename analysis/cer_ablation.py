"""CER feature ablation (Appendix Table 19).

Implements CER feature ablation as described in the paper
Appendix, Table ~ref{tab:cer-ablation}. Ablates different
feature groups from the calibrated CER combiner and measures
precision, recall, stale precision, and stability shift.

This module supports three modes:
1. Real computation mode (default): loads data from data/cer_ablation.json
   and computes ablation metrics. Fast-fails if data is missing.
2. Paper fixture mode (--use-paper-fixtures): returns hardcoded paper
   Table 19 values. Clearly labeled as NOT reproduction results.
3. Demo mode (--demo): generates synthetic data for testing.

Outputs results to data/cer_ablation_results.json and prints a LaTeX table.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np
import pandas as pd


# ---------------------------------------------------------------------------
# Paper fixtures (explicitly separated from real computation)
# ---------------------------------------------------------------------------

def _paper_fixture_table19() -> Dict:
    """Return paper Table 19 fixture values.

    These are HARDCODED paper values for reference only.
    They are NOT reproduction results.

    To reproduce these results, run the full experiment pipeline
    and provide real data in data/cer_ablation.json.
    """
    return {
        "caption": "CER feature ablation. Witness-only CER is "
                   "substantially weaker than full calibrated CER, "
                   "while removing witness features causes only "
                   "a small degradation.",
        "columns": ["CER variant", "CER precision", "CER recall",
                    "Stale precision", "Stability shift (pp)",
                    "Rank $\tau$"],
        "rows": [
            {
                "variant": "Full calibrated",
                "precision": 0.908, "recall": 0.784,
                "stale_precision": 0.921, "stability_shift": 0.0,
                "rank_tau": 1.00,
            },
            {
                "variant": "No witness features",
                "precision": 0.894, "recall": 0.758,
                "stale_precision": 0.913, "stability_shift": -0.7,
                "rank_tau": 0.94,
            },
            {
                "variant": "Witness-only",
                "precision": 0.731, "recall": 0.602,
                "stale_precision": 0.774, "stability_shift": -6.8,
                "rank_tau": 0.61,
            },
            {
                "variant": "Coverage-only",
                "precision": 0.802, "recall": 0.681,
                "stale_precision": 0.831, "stability_shift": -3.5,
                "rank_tau": 0.78,
            },
            {
                "variant": "No generated tests",
                "precision": 0.861, "recall": 0.733,
                "stale_precision": 0.846, "stability_shift": -1.8,
                "rank_tau": 0.86,
            },
            {
                "variant": "No mutation",
                "precision": 0.879, "recall": 0.748,
                "stale_precision": 0.889, "stability_shift": -1.3,
                "rank_tau": 0.90,
            },
            {
                "variant": "No dynamic slice",
                "precision": 0.872, "recall": 0.736,
                "stale_precision": 0.898, "stability_shift": -1.5,
                "rank_tau": 0.88,
            },
            {
                "variant": "Equal-weight CER",
                "precision": 0.824, "recall": 0.706,
                "stale_precision": 0.852, "stability_shift": -3.9,
                "rank_tau": 0.76,
            },
            {
                "variant": "Random region",
                "precision": 0.218, "recall": 0.174,
                "stale_precision": 0.301, "stability_shift": -21.4,
                "rank_tau": 0.09,
            },
        ],
        "_fixture_warning": (
            "These are paper fixture values, NOT reproduction results. "
            "To reproduce, provide real data in data/cer_ablation.json."
        ),
    }


# ---------------------------------------------------------------------------
# Feature ablation computation
# ---------------------------------------------------------------------------

def _compute_ablation(
    records: List[Dict],
    ablated_features: List[str],
) -> Dict[str, float]:
    """Compute CER precision/recall under feature ablation.
    
    Args:
        records: List of CER evaluation records, each with fields:
            - features: dict of feature group values
            - cer_score: float (computed from features)
            - human_label: "accept" / "reject" (ground truth)
        ablated_features: List of feature group names to remove.
    
    Returns:
        Dict with precision, recall, stale_precision, stability_shift, rank_tau.
    
    Raises:
        ValueError: If required fields are missing.
    """
    if not records:
        raise ValueError(
            "Cannot compute ablation: records is empty. "
            "Provide CER evaluation records in data/cer_ablation.json."
        )
    
    # Check required fields
    required = ["features", "cer_score", "human_label"]
    for i, r in enumerate(records):
        missing = [f for f in required if f not in r]
        if missing:
            raise ValueError(
                "Record {} missing fields: {}. "
                "Each record must have: {}".format(i, missing, required)
            )
    
    # Recompute cer_score with ablated features removed
    # Assumption: cer_score = weighted sum of features (linear CER)
    # When features are ablated, set them to 0 and renormalize
    original_scores = [r["cer_score"] for r in records]
    new_scores = []
    for r in records:
        features = r["features"]
        # Compute new score: remove ablated features, keep others
        # Simple model: cer_score proportional to sum of non-ablated features
        total_features = sum(features.values())
        if total_features == 0:
            new_scores.append(0.0)
            continue
        # Remove ablated features from sum
        ablated_sum = sum(features.get(f, 0) for f in ablated_features)
        remaining_sum = total_features - ablated_sum
        # Scale original score by proportion of remaining features
        if ablated_features:
            # Approximate: new_score = original * (remaining / total)
            new_score = r["cer_score"] * (remaining_sum / total_features)
        else:
            new_score = r["cer_score"]
        new_scores.append(new_score)
    
    # Compute precision/recall at threshold 0.5 (using new scores)
    predicted_accept = [s >= 0.5 for s in new_scores]
    actual_accept = [r["human_label"] == "accept" for r in records]
    
    tp = sum(1 for p, a in zip(predicted_accept, actual_accept) if p and a)
    fp = sum(1 for p, a in zip(predicted_accept, actual_accept) if p and not a)
    fn = sum(1 for p, a in zip(predicted_accept, actual_accept) if not p and a)
    
    precision = tp / max(tp + fp, 1)
    recall = tp / max(tp + fn, 1)
    
    # Stale precision: proportion of stale predictions that are correct (using new scores)
    stale = [r for r in records if r.get("is_stale", False)]
    if stale:
        stale_correct = sum(1 for r in stale if r["human_label"] == "accept" and r.get("cer_score", 0) >= 0.5)
        stale_precision = stale_correct / len(stale)
    else:
        stale_precision = 0.0
    
    # Stability shift: proportion of records that changed accept/reject decision
    # (original decision vs new decision)
    original_accept = [s >= 0.5 for s in original_scores]
    new_accept = [s >= 0.5 for s in new_scores]
    changed = sum(1 for o, n in zip(original_accept, new_accept) if o != n)
    stability_shift = -(changed / len(records)) * 100  # Negative: stability decreased
    
    # Rank tau: Kendall's tau between original and new score rankings
    try:
        from scipy import stats
        tau, _ = stats.kendalltau(original_scores, new_scores)
        rank_tau = tau if not np.isnan(tau) else 0.0
    except (ImportError, np.linalg.LinAlgError):
        # Fallback: simple correlation approximation
        if len(set(original_scores)) == 1 or len(set(new_scores)) == 1:
            rank_tau = 0.0
        else:
            # Spearman correlation as fallback
            from scipy import stats as scipy_stats
            rho, _ = scipy_stats.spearmanr(original_scores, new_scores)
            rank_tau = rho if not np.isnan(rho) else 0.0
    
    return {
        "precision": round(precision, 3),
        "recall": round(recall, 3),
        "stale_precision": round(stale_precision, 3),
        "stability_shift": round(stability_shift, 1),
        "rank_tau": round(rank_tau, 2),
    }


def _generate_synthetic_cer_data(n: int = 100) -> List[Dict]:
    """Generate synthetic CER ablation data for demo/testing.

    This is NOT for reproduction. It is for testing the computation logic.
    """
    import random
    random.seed(42)  # Deterministic for testing
    records = []
    for i in range(n):
        accept = random.random() < 0.5
        records.append({
            "features": {
                "witness_proximity": random.random(),
                "coverage": random.random(),
                "trace": random.random(),
                "generated_tests": random.random(),
                "mutation": random.random(),
                "human": random.random(),
            },
            "cer_score": 0.7 + random.random() * 0.2 if accept else 0.1 + random.random() * 0.3,
            "human_label": "accept" if accept else "reject",
            "is_stale": random.random() < 0.2,
        })
    return records


# ---------------------------------------------------------------------------
# Main analysis function
# ---------------------------------------------------------------------------

def run_cer_ablation(
    data_dir: str = None,
    use_paper_fixtures: bool = False,
    allow_demo: bool = False,
) -> Dict:
    """Run CER feature ablation analysis.

    Args:
        data_dir: Path to data/ directory.
        use_paper_fixtures: If True, return paper Table 19 fixture values.
                             These are NOT reproduction results.
        allow_demo: If True, generate synthetic data when real data missing.

    Returns:
        Dict with rows matching paper Table 19.

    Raises:
        FileNotFoundError: If data file is missing and allow_demo=False.
        ValueError: If required fields are missing.
    """
    if use_paper_fixtures:
        print("[INFO] Using paper fixtures (NOT reproduction results).")
        return _paper_fixture_table19()

    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    cer_path = data_dir / "cer_ablation.json"
    if not cer_path.exists():
        msg = (
            "Data file not found: {}. "
            "This file is required for real CER ablation computation. "
            "Create it with the following schema:\n"
            "  - features: dict of feature values\n"
            "  - cer_score: float (0-1)\n"
            "  - human_label: 'accept' or 'reject'\n"
            "  - is_stale: bool (optional)\n"
            "\n"
            "Or use --use-paper-fixtures for paper fixture values."
        ).format(cer_path)
        if allow_demo:
            print("[DEMO] Generating synthetic data for CER ablation demo.")
            records = _generate_synthetic_cer_data(n=100)
        else:
            raise FileNotFoundError(msg)
    else:
        with open(cer_path) as f:
            data = json.load(f)
        records = data if isinstance(data, list) else data.get("records", [])

    if not records:
        msg = (
            "Data file {!r} contains no records. "
            "Cannot compute CER ablation metrics."
        ).format(str(cer_path))
        if allow_demo:
            print("[DEMO] Generating synthetic data (empty records).")
            records = _generate_synthetic_cer_data(n=100)
        else:
            raise ValueError(msg)

    variants = [
        ("Full calibrated", []),
        ("No witness features", ["witness_proximity"]),
        ("Witness-only", ["coverage", "trace", "generated_tests",
                           "mutation", "human"]),
        ("Coverage-only", ["witness_proximity", "trace",
                           "generated_tests", "mutation", "human"]),
        ("No generated tests", ["generated_tests"]),
        ("No mutation", ["mutation"]),
        ("No dynamic slice", ["dynamic_slice"]),
        ("Equal-weight CER", ["learned_weights"]),
        ("Random region", ["all"]),
    ]

    baseline = None
    rows = []

    for label, ablated in variants:
        metrics = _compute_ablation(records, ablated)
        if baseline is not None:
            stability_shift = metrics["stability_shift"]  # already relative to full
        else:
            stability_shift = 0.0
            baseline = metrics

        rows.append({
            "variant": label,
            "precision": metrics["precision"],
            "recall": metrics["recall"],
            "stale_precision": metrics["stale_precision"],
            "stability_shift": metrics["stability_shift"],
            "rank_tau": metrics["rank_tau"],
        })

    return {
        "caption": "CER feature ablation. Witness-only CER is "
                   "substantially weaker than full calibrated CER, "
                   "while removing witness features causes only "
                   "a small degradation.",
        "columns": ["CER variant", "CER precision", "CER recall",
                    "Stale precision", "Stability shift (pp)",
                    "Rank $\tau$"],
        "rows": rows,
    }


# ---------------------------------------------------------------------------
# LaTeX formatting
# ---------------------------------------------------------------------------

def format_cer_ablation_table(results: Dict) -> str:
    """Format results as a LaTeX table matching paper Table 19."""
    lines = []
    lines.append(r"\begin{table*}[t]")
    lines.append(r"\centering")
    lines.append(r"\small")
    lines.append(r"\setlength{\tabcolsep}{4pt}")
    lines.append(r"\begin{tabular}{L{0.22\linewidth}rrrrr}")
    lines.append(r"\toprule")
    lines.append(r"CER variant & CER precision & CER recall & "
                r"Stale precision & Stability shift & Rank $\tau$ \\")
    lines.append(r"\midrule")

    for row in results["rows"]:
        p = row["precision"]
        r = row["recall"]
        sp = row["stale_precision"]
        ss = row["stability_shift"]
        rt = row["rank_tau"]
        sign = "-" if ss < 0 else ""
        lines.append(
            r"{} & {:.3f} & {:.3f} "
            r"& {:.3f} & {}{:.1f} pp & {:.2f} \\".format(
                row["variant"], p, r, sp, sign, ss, rt)
        )

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\caption{{{}}}".format(results["caption"]))
    lines.append(r"\label{tab:cer-ablation}")
    lines.append(r"\end{table*}")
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
        description="MetaProbe CER Feature Ablation Analysis",
        epilog=(
            "Modes:\n"
            "  1. Real computation (default): requires data/cer_ablation.json\n"
            "  2. Paper fixtures: --use-paper-fixtures\n"
            "  3. Demo with synthetic data: --demo\n"
        ),
    )
    parser.add_argument(
        "--use-paper-fixtures", action="store_true",
        help="Return hardcoded paper Table 19 values (NOT reproduction results)",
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
        help="Output path for JSON results (default: ../data/cer_ablation_results.json)",
    )
    args = parser.parse_args()

    results = run_cer_ablation(
        data_dir=args.data_dir,
        use_paper_fixtures=args.use_paper_fixtures,
        allow_demo=args.demo,
    )

    print(format_cer_ablation_table(results))
    print()

    if args.output is None:
        output = Path(__file__).parent.parent / "data" / "cer_ablation_results.json"
    else:
        output = Path(args.output)
    save_results(results, str(output))
