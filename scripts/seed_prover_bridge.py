#!/usr/bin/env python3
"""Seed-Prover bridge for MetaProbe Lean proofs.

The bridge never treats Seed-Prover output as trusted. It only asks Seed-Prover
for proof drafts, writes drafts under code/lean/seed_drafts, and then requires
the Lean kernel to check MetaProbe.lean through lake or lean.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LEAN_FILE = ROOT / "MetaProbe.lean"
DRAFT_DIR = ROOT / "lean" / "seed_drafts"


def find_executable(names: list[str]) -> str | None:
    for name in names:
        path = shutil.which(name)
        if path:
            return path
    return None


def run(cmd: list[str], cwd: Path = ROOT, timeout: int = 600) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=str(cwd), text=True, capture_output=True, timeout=timeout)


def lean_check() -> dict:
    lake = find_executable(["lake"])
    lean = find_executable(["lean"])
    if lake:
        result = run([lake, "build"], timeout=1200)
        return {"tool": "lake", "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    if lean:
        result = run([lean, str(LEAN_FILE)], timeout=1200)
        return {"tool": "lean", "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr}
    return {"tool": None, "returncode": 127, "stdout": "", "stderr": "Lean executable not found"}


def seed_draft(goal: str) -> dict:
    seed = find_executable(["seed-prover", "seed_prover", "seed-prover-cli"])
    if not seed:
        return {"tool": None, "returncode": 127, "stdout": "", "stderr": "Seed-Prover executable not found"}
    DRAFT_DIR.mkdir(parents=True, exist_ok=True)
    prompt = (
        "Draft a Lean 4 proof for the following MetaProbe goal. "
        "Use only definitions in MetaProbe.lean. Do not use sorry.\n\n" + goal
    )
    result = run([seed, "--prompt", prompt], timeout=1200)
    draft_path = DRAFT_DIR / "latest_seed_draft.lean"
    draft_path.write_text(result.stdout)
    return {"tool": seed, "returncode": result.returncode, "stdout": result.stdout, "stderr": result.stderr, "draft": str(draft_path)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--goal", default="theorem semOK_implies_testPass")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    report = {}
    if args.draft:
        report["seed"] = seed_draft(args.goal)
    if args.check or not args.draft:
        report["lean"] = lean_check()

    print(json.dumps(report, indent=2))
    if "lean" in report and report["lean"]["returncode"] != 0:
        sys.exit(report["lean"]["returncode"])


if __name__ == "__main__":
    main()
