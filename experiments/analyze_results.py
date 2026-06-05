#!/usr/bin/env python3
"""Analyze experiment results and generate paper tables."""

import json
import os
import sys
from typing import Any, Dict, List

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metaprobe.metrics import bootstrap_ci


def load_results(path: str) -> List[Dict]:
    with open(path) as f:
        return json.load(f)


def compute_stability(results: List[Dict]) -> Dict[str, float]:
    """Compute semantic stability per agent."""
    by_agent = {}
    for r in results:
        agent = r["agent"]
        by_agent.setdefault(agent, {"total": 0, "sem_ok": 0})
        by_agent[agent]["total"] += 1
        if r.get("sem_ok"):
            by_agent[agent]["sem_ok"] += 1

    return {a: v["sem_ok"] / max(v["total"], 1) for a, v in by_agent.items()}


def compute_sensitivity(results: List[Dict]) -> Dict[str, float]:
    """Compute semantic sensitivity for causal transforms."""
    causal_families = {"guard_relocation", "api_argument_relocation"}
    by_agent = {}
    for r in results:
        if r.get("family", "").lower() in causal_families:
            agent = r["agent"]
            by_agent.setdefault(agent, {"total": 0, "sem_ok": 0})
            by_agent[agent]["total"] += 1
            if r.get("sem_ok"):
                by_agent[agent]["sem_ok"] += 1
    return {a: v["sem_ok"] / max(v["total"], 1) for a, v in by_agent.items()}


def print_table_stability(stats: Dict[str, float]):
    print("\nTable: Invariant Stability (Stab_sem)")
    print("-" * 60)
    print(f"{'Agent':<20} {'Stab_sem':>12}")
    print("-" * 60)
    for agent, val in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"{agent:<20} {val*100:>11.1f}%")


def print_table_sensitivity(stats: Dict[str, float]):
    print("\nTable: Causal Sensitivity (Sens_sem)")
    print("-" * 60)
    print(f"{'Agent':<20} {'Sens_sem':>12}")
    print("-" * 60)
    for agent, val in sorted(stats.items(), key=lambda x: -x[1]):
        print(f"{agent:<20} {val*100:>11.1f}%")


def main():
    results_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../data/main_results.json")
    if not os.path.exists(results_path):
        print(f"Results file not found: {results_path}")
        print("Run experiments first: python experiments/run_main.py")
        sys.exit(1)

    results = load_results(results_path)
    print(f"Loaded {len(results)} results")

    stab = compute_stability(results)
    sens = compute_sensitivity(results)

    print_table_stability(stab)
    print_table_sensitivity(sens)

    out = os.path.join(os.path.dirname(results_path), "analysis_summary.json")
    summary = {"stability": stab, "sensitivity": sens}
    with open(out, 'w') as f:
        json.dump(summary, f, indent=2)
    print(f"\nSummary saved to {out}")


if __name__ == "__main__":
    main()
