#!/usr/bin/env python3
"""Demo experiment runner for MetaProbe.

This script is a DEMO runner only. It generates synthetic demo data
and writes to data/demo_results.json. It MUST NOT overwrite
data/main_results.json (the paper's main experimental results).

To run the real paper experiments, see scripts/run_paper_experiments.py.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from metaprobe.mr_spec import Task, TransformFamily
from transforms.paraphrase import IssueParaphraser
from transforms.refactor import SemanticRefactorer
from transforms.test_rewrite import EquivalentTestRewriter
from transforms.distractor import DistractorInserter
from transforms.guard_relocate import GuardRelocator
from transforms.api_relocate import APIArgRelocator
from agents.swe_agent import SWEAgent
from agents.aider import AiderAgent
from agents.openhands import OpenHandsAgent
from agents.autocoderover import AutoCodeRoverAgent
from agents.agentless import AgentlessAgent
from metaprobe.metrics import pass_predicate, sem_ok


DEMO_OUTPUT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "../data/demo_results.json",
)
MAIN_RESULTS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "../data/main_results.json",
)


def make_demo_task():
    return Task(
        repo="/tmp/demo_repo",
        issue="Fix the bug where user login fails when password contains special characters.",
        failing_tests=["test_login.py::test_special_chars"],
        regression_tests=["test_login.py::test_normal_login"],
        repo_path="/tmp/demo_repo",
        task_id="demo__login-001",
        witness_patch="--- a/auth.py\n+++ b/auth.py\n@@ -10,1 +10,1 @@\n- if len(pwd) > 0:\n+ if len(pwd) > 0 and any(c in special for c in pwd):\n",
    )


def _main_results_exist():
    """Check if main_results.json exists and appears to be real data (>1000 bytes)."""
    if not os.path.exists(MAIN_RESULTS_PATH):
        return False
    return os.path.getsize(MAIN_RESULTS_PATH) > 1000


def _confirm_overwrite_main_results():
    """Ask user to confirm if they really want to overwrite main_results.json.

    In non-interactive environments, raise an error.
    """
    if not _main_results_exist():
        return True
    msg = (
        "[ERROR] {!r} already exists with size > 1000 bytes.\n"
        "This file contains the paper's main experimental results.\n"
        "Overwriting it would destroy real experimental data.\n"
        "Please move or rename the existing file before running the demo,\n"
        "or explicitly delete it if you intend to replace it.\n"
        "Demo output goes to: {}\n"
    ).format(MAIN_RESULTS_PATH, DEMO_OUTPUT_PATH)
    print(msg)
    raise SystemExit(1)


def run_demo():
    """Run the demo experiment and save to demo_results.json.

    This function is separate from main() to allow programmatic use.
    """
    print("=" * 60)
    print("MetaProbe Demo Experiment Runner")
    print("=" * 60)
    print("[INFO] This is a DEMO runner using synthetic data.")
    print("[INFO] Output will be written to: {}".format(DEMO_OUTPUT_PATH))
    print("[INFO] To reproduce paper results, use the scripts in scripts/")
    print()

    # Prevent accidental overwrite of main results
    _confirm_overwrite_main_results()

    llm = None
    try:
        from resilient_llm_client import ResilientLLMClient
        llm = ResilientLLMClient()
        print("[OK] LLM client loaded")
    except Exception as e:
        print("[WARN] LLM client not available: {}".format(e))
        print("Running in mock mode...")

    task = make_demo_task()
    print("Task: {}".format(task.task_id))
    print("Issue: {}...".format(task.issue[:80]))

    transforms = [
        IssueParaphraser(llm),
        SemanticRefactorer(llm),
        EquivalentTestRewriter(llm),
        DistractorInserter(llm),
        GuardRelocator(llm),
        APIArgRelocator(llm),
    ]

    agents = [
        SWEAgent(llm),
        AiderAgent(llm),
        OpenHandsAgent(llm),
        AutoCodeRoverAgent(llm),
        AgentlessAgent(llm),
    ]

    results = []
    for tf in transforms:
        print("\n--- Transform: {} ---".format(tf.name))
        if not tf.pre(task):
            print("  SKIP: precondition not met")
            continue
        tt = tf.trans(task)
        print("  Transformed issue: {}...".format(tt.issue[:80]))

        for agent in agents:
            print("  Agent: {}...".format(agent.name), end=" ")
            patch = agent.solve_transformed(tt)
            passed = pass_predicate(tt, patch)
            cer = getattr(task, 'cer_region', [])
            sem = sem_ok(tt, patch, cer)
            result = {
                "transform": tf.name,
                "family": tf.family.value if hasattr(tf.family, 'value') else str(tf.family),
                "agent": agent.name,
                "pass": passed,
                "sem_ok": sem,
                "patch_review": patch[:200],
            }
            results.append(result)
            print("pass={}, sem_ok={}".format(passed, sem))

    os.makedirs(os.path.dirname(DEMO_OUTPUT_PATH), exist_ok=True)
    with open(DEMO_OUTPUT_PATH, 'w') as f:
        json.dump(results, f, indent=2)
    print("\n[INFO] Demo results saved to {}".format(DEMO_OUTPUT_PATH))
    print("[INFO] Total demo results: {}".format(len(results)))
    print("\n[NOTE] These are DEMO results only.")
    print("To reproduce paper Table 1-7, run: python scripts/run_paper_experiments.py")


def main():
    """Entry point with CLI usage instructions."""
    import argparse

    parser = argparse.ArgumentParser(
        description="MetaProbe Demo Experiment Runner",
        epilog=(
            "This script runs a demo with synthetic data.\n"
            "It writes to data/demo_results.json and will NOT overwrite\n"
            "data/main_results.json.\n"
            "To reproduce paper results, use: python scripts/run_paper_experiments.py"
        ),
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Skip main_results.json overwrite check (DANGEROUS, for development only)",
    )
    args = parser.parse_args()

    if args.force:
        print("[WARN] --force specified, skipping overwrite check")

    run_demo()


if __name__ == "__main__":
    main()
