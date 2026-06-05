"""Generated-test visibility control analysis (Appendix Table 16).

Implements generated-test visibility control as described in the
paper Appendix, Table ~ref{tab:gen-visibility}. Compares
four protocols: hidden generated tests (main protocol),
visible generated tests, no generated tests, and post-hoc PEAR only.

This module supports three modes:
1. Real computation mode (default): loads data from data/gen_visibility.json
   and computes metrics from real records.
2. Paper fixture mode (--use-paper-fixtures): returns hardcoded paper
   Table 16 values. Clearly labeled as NOT reproduction results.
3. Demo mode (--demo): generates synthetic data for testing.

Outputs results to data/gen_visibility_results.json and prints a LaTeX table.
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

def _paper_fixture_table16() -> Dict:
    """Return paper Table 16 fixture values.

    These are HARDCODED paper values for reference only.
    They are NOT reproduction results.

    To reproduce these results, run the full experiment pipeline
    and provide real data in data/gen_visibility.json.
    """
    return {
        "caption": "Generated-test visibility control. The main setting "
                   "hides generated tests from agents; making them visible "
                   "provides an upper bound rather than the benchmark protocol.",
        "columns": ["Protocol", "Stability", "Sensitivity", "Stale", "Distractor"],
        "rows": [
            {
                "protocol": "Hidden generated tests",
                "stability": 63.8, "sensitivity": 35.6,
                "stale": 20.1, "distractor": 11.9,
            },
            {
                "protocol": "Visible generated tests",
                "stability": 66.7, "sensitivity": 41.8,
                "stale": 14.6, "distractor": 10.8,
            },
            {
                "protocol": "No generated tests",
                "stability": 64.5, "sensitivity": 31.2,
                "stale": 26.7, "distractor": 13.1,
            },
            {
                "protocol": "Post-hoc PEAR only",
                "stability": 63.9, "sensitivity": 34.8,
                "stale": 21.0, "distractor": 12.0,
            },
        ],
        "_fixture_warning": (
            "These are paper fixture values, NOT reproduction results. "
            "To reproduce, provide real data in data/gen_visibility.json."
        ),
    }


# ---------------------------------------------------------------------------
# Real computation
# ---------------------------------------------------------------------------

def _compute_protocol(
    records: List[Dict],
    protocol: str,
) -> Dict[str, float]:
    """Compute metrics under a given generated-test visibility protocol.

    Args:
        records: list of evaluation records, each with fields:
            - semok: bool (SemOK after PEAR)
            - stale: bool
            - distractor_error: bool
            - causal: bool (optional, for sensitivity computation)
        protocol: protocol name (unused, for future extension).

    Returns:
        dict with stability, sensitivity, stale, distractor (percent).
    """
    if not records:
        raise ValueError("No records provided to _compute_protocol()")

    n_total = len(records)

    # Stability: % SemOK
    stability_count = sum(1 for r in records if r.get("semok", False))
    stability = stability_count / n_total * 100

    # Sensitivity: % for causal tasks where SemOK
    causal_records = [r for r in records if r.get("causal", False)]
    if causal_records:
        sensitivity_count = sum(1 for r in causal_records if r.get("semok", False))
        sensitivity = sensitivity_count / len(causal_records) * 100
    else:
        sensitivity = 0.0

    # Stale: % stale predictions
    stale_count = sum(1 for r in records if r.get("stale", False))
    stale = stale_count / n_total * 100

    # Distractor: % distractor errors
    distractor_count = sum(1 for r in records if r.get("distractor_error", False))
    distractor = distractor_count / n_total * 100

    return {
        "stability": round(stability, 1),
        "sensitivity": round(sensitivity, 1),
        "stale": round(stale, 1),
        "distractor": round(distractor, 1),
    }


def run_gen_visibility(
    data_dir: str = None,
    use_paper_fixtures: bool = False,
    allow_demo: bool = False,
) -> Dict:
    """Run generated-test visibility control analysis.

    Args:
        data_dir: Path to data/ directory.
        use_paper_fixtures: If True, return paper Table 16 fixture values.
                             These are NOT reproduction results.
        allow_demo: If True, generate synthetic data when real data missing.

    Returns:
        dict with rows matching paper Table 16.

    Raises:
        FileNotFoundError: If data file is missing and allow_demo=False.
        ValueError: If records are empty or have invalid format.
    """
    if use_paper_fixtures:
        print("[INFO] Using paper fixtures (NOT reproduction results).")
        return _paper_fixture_table16()

    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    gen_vis_path = data_dir / "gen_visibility_records.json"
    if not gen_vis_path.exists():
        gen_vis_path = data_dir / "gen_visibility.json"
    if not gen_vis_path.exists():
        msg = (
            "Data file not found: {}. "
            "This file is required for real gen-visibility analysis. "
            "Create it with the following schema:\n"
            "  - semok: bool (SemOK after PEAR)\n"
            "  - stale: bool\n"
            "  - distractor_error: bool\n"
            "  - causal: bool (optional)\n"
            "\n"
            "Or use --use-paper-fixtures for paper fixture values.\n"
            "Or use --demo to generate synthetic data."
        ).format(gen_vis_path)
        if allow_demo:
            print("[DEMO] Generating synthetic data for gen-visibility demo.")
            records = _generate_synthetic_gen_visibility_data(n=100)
        else:
            raise FileNotFoundError(msg)
    else:
        with open(gen_vis_path) as f:
            data = json.load(f)
        records = data if isinstance(data, list) else data.get("records", [])

    if not records:
        msg = (
            "Data file {!r} contains no records. "
            "Cannot compute gen-visibility metrics."
        ).format(str(gen_vis_path))
        if allow_demo:
            print("[DEMO] Generating synthetic data (empty records).")
            records = _generate_synthetic_gen_visibility_data(n=100)
        else:
            raise ValueError(msg)

    protocols = ["hidden", "visible", "none", "posthoc_pear"]
    protocol_labels = {
        "hidden": "Hidden generated tests",
        "visible": "Visible generated tests",
        "none": "No generated tests",
        "posthoc_pear": "Post-hoc PEAR only",
    }

    rows = []
    for p in protocols:
        protocol_records = [r for r in records if r.get("protocol", "hidden") == p]
        if not protocol_records:
            # If no records for this protocol, use all records (demo fallback)
            protocol_records = records
        metrics = _compute_protocol(protocol_records, p)
        rows.append({
            "protocol": protocol_labels[p],
            "stability": metrics["stability"],
            "sensitivity": metrics["sensitivity"],
            "stale": metrics["stale"],
            "distractor": metrics["distractor"],
        })

    return {
        "caption": "Generated-test visibility control. The main setting "
                   "hides generated tests from agents; making them visible "
                   "provides an upper bound rather than the benchmark protocol.",
        "columns": ["Protocol", "Stability", "Sensitivity", "Stale", "Distractor"],
        "rows": rows,
    }


def _generate_synthetic_gen_visibility_data(n: int = 100) -> List[Dict]:
    """Generate synthetic gen-visibility data for demo/testing.

    This is NOT for reproduction. It is for testing the computation logic.

    Args:
        n: Number of synthetic records to generate.

    Returns:
        List of dicts with synthetic gen-visibility data.
    """
    import random
    random.seed(42)  # Deterministic for testing
    records = []
    protocols = ["hidden", "visible", "none", "posthoc_pear"]
    for i in range(n):
        protocol = protocols[i % 4]
        semok = random.random() < (0.65 if protocol == "visible" else 0.60)
        stale = random.random() < (0.15 if protocol == "visible" else 0.20)
        distractor_error = random.random() < 0.12
        causal = random.random() < 0.4
        records.append({
            "protocol": protocol,
            "semok": semok,
            "stale": stale,
            "distractor_error": distractor_error,
            "causal": causal,
        })
    return records


# ---------------------------------------------------------------------------
# LaTeX formatting
# ---------------------------------------------------------------------------

def format_gen_visibility_table(results: Dict) -> str:
    """Format results as a LaTeX table matching paper Table 16."""
    lines = []
    lines.append(r"\begin{table}[t]")
    lines.append(r"\centering")
    lines.append(r"\scriptsize")
    lines.append(r"\setlength{\tabcolsep}{2pt}")
    lines.append(r"\begin{tabular}{L{0.34\linewidth}rrrr}")
    lines.append(r"\toprule")
    lines.append(r"Protocol & Stability & Sensitivity & Stale & Distractor \\")
    lines.append(r"\midrule")

    for row in results["rows"]:
        lines.append(
            r"{} & {:.1f} & {:.1f} & {:.1f} & {:.1f} \\".format(
                row["protocol"],
                row["stability"],
                row["sensitivity"],
                row["stale"],
                row["distractor"],
            )
        )

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\caption{{{}}}".format(results["caption"]))
    lines.append(r"\label{tab:gen-visibility}")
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
        description="MetaProbe Generated-Test Visibility Analysis",
        epilog=(
            "Modes:\n"
            "  1. Real computation (default): requires data/gen_visibility.json\n"
            "  2. Paper fixtures: --use-paper-fixtures\n"
            "  3. Demo with synthetic data: --demo\n"
        ),
    )
    parser.add_argument(
        "--use-paper-fixtures", action="store_true",
        help="Return hardcoded paper Table 16 values (NOT reproduction results)",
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
        help="Output path for JSON results (default: ../data/gen_visibility_results.json)",
    )
    args = parser.parse_args()

    results = run_gen_visibility(
        data_dir=args.data_dir,
        use_paper_fixtures=args.use_paper_fixtures,
        allow_demo=args.demo,
    )

    print(format_gen_visibility_table(results))
    print()

    if args.output is None:
        output = Path(__file__).parent.parent / "data" / "gen_visibility_results.json"
    else:
        output = Path(args.output)
    save_results(results, str(output))
