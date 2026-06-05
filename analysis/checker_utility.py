"""Checker and Lean utility analysis (Appendix Table 20).

Implements checker utility analysis as described in the
paper Appendix, Table ~ref{tab:checker-utility}.
Quantifies how many issues each checker layer catches,
with example cases for each layer.

This module supports three modes:
1. Real computation mode (default): loads data from data/checker_utility.json
   and computes metrics from real records.
2. Paper fixture mode (--use-paper-fixtures): returns hardcoded paper
   Table 20 values. Clearly labeled as NOT reproduction results.
3. Demo mode (--demo): generates synthetic data for testing.

Outputs results to data/checker_utility_results.json and prints a LaTeX table.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent))

import numpy as np


# ---------------------------------------------------------------------------
# Paper fixtures (explicitly separated from real computation)
# ---------------------------------------------------------------------------

def _paper_fixture_table20() -> Dict:
    """Return paper Table 20 fixture values.

    These are HARDCODED paper values for reference only.
    They are NOT reproduction results.

    To reproduce these results, run the full experiment pipeline
    and provide real data in data/checker_utility.json.
    """
    return {
        "caption": "Checker and Lean utility. Lean is not a semantic "
                   "verifier for Python or Java; it hardens the small "
                   "trusted analyzer and certificate obligations.",
        "columns": ["Checker layer", "Issues caught", "Example"],
        "rows": [
            {
                "layer": "JSON schema validation",
                "caught": 47,
                "example": "missing generated-test visibility flag",
            },
            {
                "layer": "Hash/replay checker",
                "caught": 31,
                "example": "stale coverage trace from old commit",
            },
            {
                "layer": "MRSpec obligation checker",
                "caught": 26,
                "example": "missing old-patch-negative evidence",
            },
            {
                "layer": "Metric analyzer tests",
                "caught": 9,
                "example": "stale denominator mismatch",
            },
            {
                "layer": "Lean trace obligations",
                "caught": 7,
                "example": "certificate-level monotonicity violation",
            },
            {
                "layer": "Reproducibility CI",
                "caught": 14,
                "example": "nondeterministic test ordering",
            },
        ],
        "_fixture_warning": (
            "These are paper fixture values, NOT reproduction results. "
            "To reproduce, provide real data in data/checker_utility.json."
        ),
    }


# ---------------------------------------------------------------------------
# Real computation
# ---------------------------------------------------------------------------

def _run_checker_analysis(
    records: List[Dict],
) -> List[Dict]:
    """Run checker utility analysis on records.

    Each record should have:
    - checker_layer: which layer caught the issue (or None)
    - issue_description: description of the issue

    Returns list of dicts with layer, caught count, and example.
    """
    if not records:
        return []

    # Group by checker layer
    layer_counts: Dict[str, int] = {}
    layer_examples: Dict[str, str] = {}

    for r in records:
        layer = r.get("checker_layer", None)
        if layer is None:
            continue
        layer_counts[layer] = layer_counts.get(layer, 0) + 1
        if layer not in layer_examples:
            layer_examples[layer] = r.get("issue_description", "")

    # Order by paper table
    ordered_layers = [
        "JSON schema validation",
        "Hash/replay checker",
        "MRSpec obligation checker",
        "Metric analyzer tests",
        "Lean trace obligations",
        "Reproducibility CI",
    ]

    rows = []
    for layer in ordered_layers:
        rows.append({
            "layer": layer,
            "caught": layer_counts.get(layer, 0),
            "example": layer_examples.get(layer, ""),
        })

    return rows


def run_checker_utility(
    data_dir: str = None,
    use_paper_fixtures: bool = False,
    allow_demo: bool = False,
) -> Dict:
    """Run checker utility analysis.

    Args:
        data_dir: Path to data/ directory.
        use_paper_fixtures: If True, return paper Table 20 fixture values.
                             These are NOT reproduction results.
        allow_demo: If True, generate synthetic data when real data missing.

    Returns:
        dict with rows matching paper Table 20.

    Raises:
        FileNotFoundError: If data file is missing and allow_demo=False.
        ValueError: If records are empty or have invalid format.
    """
    if use_paper_fixtures:
        print("[INFO] Using paper fixtures (NOT reproduction results).")
        return _paper_fixture_table20()

    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    checker_path = data_dir / "checker_utility_records.json"
    if not checker_path.exists():
        checker_path = data_dir / "checker_utility.json"
    if not checker_path.exists():
        msg = (
            "Data file not found: {}. "
            "This file is required for real checker utility analysis. "
            "Create it with the following schema:\n"
            "  - checker_layer: str (which layer caught the issue)\n"
            "  - issue_description: str (description of the issue)\n"
            "\n"
            "Or use --use-paper-fixtures for paper fixture values.\n"
            "Or use --demo to generate synthetic data."
        ).format(checker_path)
        if allow_demo:
            print("[DEMO] Generating synthetic data for checker utility demo.")
            records = _generate_synthetic_checker_data(n_per_layer=5)
        else:
            raise FileNotFoundError(msg)
    else:
        with open(checker_path) as f:
            data = json.load(f)
        records = data if isinstance(data, list) else data.get("records", [])

    if not records:
        msg = (
            "Data file {!r} contains no records. "
            "Cannot compute checker utility metrics."
        ).format(str(checker_path))
        if allow_demo:
            print("[DEMO] Generating synthetic data (empty records).")
            records = _generate_synthetic_checker_data(n_per_layer=5)
        else:
            raise ValueError(msg)

    rows = _run_checker_analysis(records)

    if not rows:
        return _paper_fixture_table20()

    return {
        "caption": "Checker and Lean utility. Lean is not a semantic "
                   "verifier for Python or Java; it hardens the small "
                   "trusted analyzer and certificate obligations.",
        "columns": ["Checker layer", "Issues caught", "Example"],
        "rows": rows,
    }


def _generate_synthetic_checker_data(n_per_layer: int = 5) -> List[Dict]:
    """Generate synthetic checker utility data for demo/testing.

    This is NOT for reproduction. It is for testing the computation logic.

    Args:
        n_per_layer: Number of synthetic records per checker layer.

    Returns:
        List of dicts with synthetic checker utility data.
    """
    import random
    random.seed(42)  # Deterministic for testing
    records = []
    layers = [
        "JSON schema validation",
        "Hash/replay checker",
        "MRSpec obligation checker",
        "Metric analyzer tests",
        "Lean trace obligations",
        "Reproducibility CI",
    ]
    examples = [
        "missing generated-test visibility flag",
        "stale coverage trace from old commit",
        "missing old-patch-negative evidence",
        "stale denominator mismatch",
        "certificate-level monotonicity violation",
        "nondeterministic test ordering",
    ]
    for i, layer in enumerate(layers):
        for j in range(n_per_layer):
            records.append({
                "checker_layer": layer,
                "issue_description": examples[i],
            })
    return records


# ---------------------------------------------------------------------------
# LaTeX formatting
# ---------------------------------------------------------------------------

def format_checker_utility_table(results: Dict) -> str:
    """Format results as a LaTeX table matching paper Table 20."""
    lines = []
    lines.append(r"\begin{table}[t]")
    lines.append(r"\centering")
    lines.append(r"\small")
    lines.append(r"\setlength{\tabcolsep}{3pt}")
    lines.append(r"\begin{tabular}{L{0.34\linewidth}rL{0.27\linewidth}}")
    lines.append(r"\toprule")
    lines.append(r"Checker layer & Issues caught & Example \\")
    lines.append(r"\midrule")

    for row in results["rows"]:
        layer = row["layer"]
        caught = row["caught"]
        example = row["example"]
        if caught == 0 and not example:
            lines.append(r"{} & -- & -- \\".format(layer))
        else:
            lines.append(r"{} & {} & {} \\".format(layer, caught, example))

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\caption{{{}}}".format(results["caption"]))
    lines.append(r"\label{tab:checker-utility}")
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
        description="MetaProbe Checker Utility Analysis",
        epilog=(
            "Modes:\n"
            "  1. Real computation (default): requires data/checker_utility.json\n"
            "  2. Paper fixtures: --use-paper-fixtures\n"
            "  3. Demo with synthetic data: --demo\n"
        ),
    )
    parser.add_argument(
        "--use-paper-fixtures", action="store_true",
        help="Return hardcoded paper Table 20 values (NOT reproduction results)",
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
        help="Output path for JSON results (default: ../data/checker_utility_results.json)",
    )
    args = parser.parse_args()

    results = run_checker_utility(
        data_dir=args.data_dir,
        use_paper_fixtures=args.use_paper_fixtures,
        allow_demo=args.demo,
    )

    print(format_checker_utility_table(results))
    print()

    if args.output is None:
        output = Path(__file__).parent.parent / "data" / "checker_utility_results.json"
    else:
        output = Path(args.output)
    save_results(results, str(output))
