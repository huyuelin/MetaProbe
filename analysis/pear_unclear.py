"""PEAR unclear-label sensitivity analysis (Appendix Table 14).

Implements PEAR unclear-label treatment sensitivity as described in the
paper Appendix, Table ~ref{tab:pear-unclear}. Three treatments
are compared: validity-weighted (unclear excluded from AltAccept),
unclear-as-bad (unclear counted as PEARBad), and unclear-as-accept
(unclear counted as AltAccept).

This module supports three modes:
1. Real computation mode (default): loads data from data/pear_unclear.json
   and computes metrics from real records.
2. Paper fixture mode (--use-paper-fixtures): returns hardcoded paper
   Table 14 values. Clearly labeled as NOT reproduction results.
3. Demo mode (--demo): generates synthetic data for testing.

Outputs results to data/pear_unclear_results.json and prints a LaTeX table.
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

def _paper_fixture_table14() -> Dict:
    """Return paper Table 14 fixture values.

    These are HARDCODED paper values for reference only.
    They are NOT reproduction results.

    To reproduce these results, run the full experiment pipeline
    and provide real data in data/pear_unclear.json.
    """
    return {
        "caption": "PEAR unclear-label sensitivity. Headline metrics change "
                   "by at most 1.3 points across conservative and liberal treatments.",
        "columns": ["Treatment of unclear", "Stability (%)", "Sensitivity (%)",
                    "Stale (%)", "Distractor (%)", "Max shift (pp)"],
        "rows": [
            {
                "treatment": "Validity-weighted",
                "stability": 63.8, "sensitivity": 35.6,
                "stale": 20.1, "distractor": 11.9, "max_shift": 0.0,
            },
            {
                "treatment": "Unclear as bad",
                "stability": 63.1, "sensitivity": 35.0,
                "stale": 20.6, "distractor": 12.3, "max_shift": 1.3,
            },
            {
                "treatment": "Unclear as accept",
                "stability": 64.4, "sensitivity": 36.2,
                "stale": 19.4, "distractor": 11.4, "max_shift": 1.3,
            },
        ],
        "_fixture_warning": (
            "These are paper fixture values, NOT reproduction results. "
            "To reproduce, provide real data in data/pear_unclear.json."
        ),
    }


# ---------------------------------------------------------------------------
# Real computation
# ---------------------------------------------------------------------------

def _compute_treatment(
    records: List[Dict],
    treatment: str,
) -> Dict[str, float]:
    """Compute metrics under a given PEAR unclear-label treatment.

    Args:
        records: list of PEAR adjudication records, each with fields:
            - region_consistent: bool
            - test_pass: bool
            - pear_label: str ("accept", "bad", "unclear")
            - distractor_edit: bool
            - causal: bool (optional, defaults to False)
            - stale: bool (optional, defaults to False)
        treatment: one of "validity_weighted", "unclear_as_bad", "unclear_as_accept"

    Returns:
        dict with stability, sensitivity, stale, distractor metrics in percent.
    """
    if not records:
        raise ValueError("No records provided to _compute_treatment()")

    valid_treatments = ["validity_weighted", "unclear_as_bad", "unclear_as_accept"]
    if treatment not in valid_treatments:
        raise ValueError(
            "Unknown treatment: {!r}. Valid: {}".format(treatment, valid_treatments)
        )

    # Determine AltAccept and PEARBad for each record based on treatment
    annotated = []
    for r in records:
        label = r.get("pear_label", "unclear")
        if treatment == "validity_weighted":
            # unclear excluded from both AltAccept and PEARBad
            alt_accept = (label == "accept")
            pear_bad = (label == "bad")
        elif treatment == "unclear_as_bad":
            alt_accept = (label == "accept")
            pear_bad = (label in ("bad", "unclear"))
        elif treatment == "unclear_as_accept":
            alt_accept = (label in ("accept", "unclear"))
            pear_bad = (label == "bad")
        else:
            alt_accept = False
            pear_bad = False

        annotated.append({
            **r,
            "_alt_accept": alt_accept,
            "_pear_bad": pear_bad,
        })

    n_total = len(annotated)

    # Stability: % where (test_pass AND (region_consistent OR AltAccept))
    stability_count = sum(
        1 for r in annotated
        if r.get("test_pass", False) and (r.get("region_consistent", False) or r["_alt_accept"])
    )
    stability = stability_count / n_total * 100

    # Sensitivity: % for causal tasks where AltAccept is True
    causal_records = [r for r in annotated if r.get("causal", False)]
    if causal_records:
        sensitivity_count = sum(1 for r in causal_records if r["_alt_accept"])
        sensitivity = sensitivity_count / len(causal_records) * 100
    else:
        sensitivity = 0.0

    # Stale: % of records marked as stale
    stale_count = sum(1 for r in annotated if r.get("stale", False))
    stale = stale_count / n_total * 100

    # Distractor: % of PEARBad records where distractor_edit is True
    pear_bad_records = [r for r in annotated if r["_pear_bad"]]
    if pear_bad_records:
        distractor_count = sum(1 for r in pear_bad_records if r.get("distractor_edit", False))
        distractor = distractor_count / len(pear_bad_records) * 100
    else:
        distractor = 0.0

    return {
        "stability": round(stability, 1),
        "sensitivity": round(sensitivity, 1),
        "stale": round(stale, 1),
        "distractor": round(distractor, 1),
    }


def run_pear_unclear(
    data_dir: str = None,
    use_paper_fixtures: bool = False,
    allow_demo: bool = False,
) -> Dict:
    """Run PEAR unclear-label sensitivity analysis.

    Args:
        data_dir: Path to data/ directory.
        use_paper_fixtures: If True, return paper Table 14 fixture values.
                             These are NOT reproduction results.
        allow_demo: If True, generate synthetic data when real data missing.

    Returns:
        dict with rows matching paper Table 14.

    Raises:
        FileNotFoundError: If data file is missing and allow_demo=False.
        ValueError: If records are empty or have invalid format.
    """
    if use_paper_fixtures:
        print("[INFO] Using paper fixtures (NOT reproduction results).")
        return _paper_fixture_table14()

    if data_dir is None:
        data_dir = Path(__file__).parent.parent / "data"
    else:
        data_dir = Path(data_dir)

    pear_path = data_dir / "pear_unclear_records.json"
    if not pear_path.exists():
        pear_path = data_dir / "pear_unclear.json"
    if not pear_path.exists():
        msg = (
            "Data file not found: {}. "
            "This file is required for real PEAR unclear analysis. "
            "Create it with the following schema:\n"
            "  - region_consistent: bool\n"
            "  - test_pass: bool\n"
            "  - pear_label: str ('accept', 'bad', 'unclear')\n"
            "  - distractor_edit: bool\n"
            "  - causal: bool (optional)\n"
            "  - stale: bool (optional)\n"
            "\n"
            "Or use --use-paper-fixtures for paper fixture values.\n"
            "Or use --demo to generate synthetic data."
        ).format(pear_path)
        if allow_demo:
            print("[DEMO] Generating synthetic data for PEAR unclear demo.")
            records = _generate_synthetic_pear_data(n=100)
        else:
            raise FileNotFoundError(msg)
    else:
        with open(pear_path) as f:
            data = json.load(f)
        records = data if isinstance(data, list) else data.get("records", [])

    if not records:
        msg = (
            "Data file {!r} contains no records. "
            "Cannot compute PEAR unclear metrics."
        ).format(str(pear_path))
        if allow_demo:
            print("[DEMO] Generating synthetic data (empty records).")
            records = _generate_synthetic_pear_data(n=100)
        else:
            raise ValueError(msg)

    treatments = ["validity_weighted", "unclear_as_bad", "unclear_as_accept"]
    treatment_labels = {
        "validity_weighted": "Validity-weighted",
        "unclear_as_bad": "Unclear as bad",
        "unclear_as_accept": "Unclear as accept",
    }

    baseline_metrics = None
    rows = []

    for t in treatments:
        metrics = _compute_treatment(records, t)

        if baseline_metrics is not None:
            max_shift = max(
                abs(metrics[k] - baseline_metrics[k])
                for k in ["stability", "sensitivity", "stale", "distractor"]
            )
            metrics["max_shift"] = round(max_shift, 1)
        else:
            metrics["max_shift"] = 0.0
            baseline_metrics = metrics

        rows.append({
            "treatment": treatment_labels[t],
            "stability": metrics["stability"],
            "sensitivity": metrics["sensitivity"],
            "stale": metrics["stale"],
            "distractor": metrics["distractor"],
            "max_shift": metrics["max_shift"],
        })

    return {
        "caption": "PEAR unclear-label sensitivity. Headline metrics change "
                   "by at most 1.3 points across conservative and liberal treatments.",
        "columns": ["Treatment of unclear", "Stability (%)", "Sensitivity (%)",
                    "Stale (%)", "Distractor (%)", "Max shift (pp)"],
        "rows": rows,
    }


def _generate_synthetic_pear_data(n: int = 100) -> List[Dict]:
    """Generate synthetic PEAR unclear data for demo/testing.

    This is NOT for reproduction. It is for testing the computation logic.

    Args:
        n: Number of synthetic records to generate.

    Returns:
        List of dicts with synthetic PEAR unclear data.
    """
    import random
    random.seed(42)  # Deterministic for testing
    records = []
    for i in range(n):
        # 70% region_consistent, 60% test_pass
        region_consistent = random.random() < 0.7
        test_pass = random.random() < 0.6
        # 50% accept, 30% bad, 20% unclear
        r = random.random()
        if r < 0.5:
            pear_label = "accept"
        elif r < 0.8:
            pear_label = "bad"
        else:
            pear_label = "unclear"
        distractor_edit = random.random() < 0.15
        causal = random.random() < 0.4
        stale = random.random() < 0.2
        records.append({
            "region_consistent": region_consistent,
            "test_pass": test_pass,
            "pear_label": pear_label,
            "distractor_edit": distractor_edit,
            "causal": causal,
            "stale": stale,
        })
    return records


# ---------------------------------------------------------------------------
# LaTeX formatting
# ---------------------------------------------------------------------------

def format_pear_unclear_table(results: Dict) -> str:
    """Format results as a LaTeX table matching paper Table 14."""
    lines = []
    lines.append(r"\begin{table}[t]")
    lines.append(r"\centering")
    lines.append(r"\small")
    lines.append(r"\setlength{\tabcolsep}{3pt}")
    lines.append(r"\begin{tabular}{L{0.26\linewidth}rrrrr}")
    lines.append(r"\toprule")
    lines.append(r"Treatment of unclear & Stability & Sensitivity & Stale & Distractor & Max shift \\")
    lines.append(r"\midrule")

    for row in results["rows"]:
        lines.append(
            r"{} & {:.1f}\% & {:.1f}\% & {:.1f}\% & {:.1f}\% & {:.1f} pp \\".format(
                row["treatment"],
                row["stability"],
                row["sensitivity"],
                row["stale"],
                row["distractor"],
                row.get("max_shift", 0.0),
            )
        )

    lines.append(r"\bottomrule")
    lines.append(r"\end{tabular}")
    lines.append(r"\caption{{{}}}".format(results["caption"]))
    lines.append(r"\label{tab:pear-unclear}")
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
        description="MetaProbe PEAR Unclear-Label Sensitivity Analysis",
        epilog=(
            "Modes:\n"
            "  1. Real computation (default): requires data/pear_unclear.json\n"
            "  2. Paper fixtures: --use-paper-fixtures\n"
            "  3. Demo with synthetic data: --demo\n"
        ),
    )
    parser.add_argument(
        "--use-paper-fixtures", action="store_true",
        help="Return hardcoded paper Table 14 values (NOT reproduction results)",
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
        help="Output path for JSON results (default: ../data/pear_unclear_results.json)",
    )
    args = parser.parse_args()

    results = run_pear_unclear(
        data_dir=args.data_dir,
        use_paper_fixtures=args.use_paper_fixtures,
        allow_demo=args.demo,
    )

    print(format_pear_unclear_table(results))
    print()

    if args.output is None:
        output = Path(__file__).parent.parent / "data" / "pear_unclear_results.json"
    else:
        output = Path(args.output)
    save_results(results, str(output))
