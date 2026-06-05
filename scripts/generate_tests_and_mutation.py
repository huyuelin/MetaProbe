#!/usr/bin/env python3
"""Generate Hypothesis tests from a witness patch and run mutmut."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from metaprobe.generated_tests import compute_mutation_score, generate_tests, write_generated_tests
from metaprobe.mr_spec import Task


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True, help="Checked-out repository path")
    parser.add_argument("--patch", required=True, help="Witness patch file")
    parser.add_argument("--task-id", default="unknown")
    parser.add_argument("--issue", default="")
    parser.add_argument("--num-tests", type=int, default=5)
    parser.add_argument("--paths-to-mutate", default="", help="Comma-separated paths relative to --repo")
    parser.add_argument("--skip-mutmut", action="store_true")
    parser.add_argument("--output", default="", help="Optional JSON report path")
    args = parser.parse_args()

    repo = Path(args.repo).resolve()
    patch_path = Path(args.patch).resolve()
    assert repo.is_dir(), f"repo does not exist: {repo}"
    assert patch_path.exists(), f"patch file does not exist: {patch_path}"

    witness_patch = patch_path.read_text(encoding="utf-8")
    task = Task(
        repo=str(repo),
        repo_path=str(repo),
        issue=args.issue,
        failing_tests=[],
        regression_tests=[],
        task_id=args.task_id,
        witness_patch=witness_patch,
    )
    tests = generate_tests(task, witness_patch, num_tests=args.num_tests)
    assert tests, "No generated tests. The patch must contain a Python guard in a function context."
    test_paths = write_generated_tests(str(repo), tests)

    report = {
        "task_id": args.task_id,
        "repo": str(repo),
        "patch": str(patch_path),
        "generated_tests": test_paths,
    }
    if not args.skip_mutmut:
        mutate_paths = [p.strip() for p in args.paths_to_mutate.split(",") if p.strip()] or None
        report["mutation"] = compute_mutation_score(str(repo), test_paths, paths_to_mutate=mutate_paths)

    text = json.dumps(report, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
