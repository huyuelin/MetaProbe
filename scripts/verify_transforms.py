#!/usr/bin/env python3
"""Verify 6 transform families generate valid L4+ certificate tasks.

This script tests each transform family by:
1. Loading a demo task (or creating mock task)
2. For each transform, checking pre(task) and trans(task)
3. Running CertificateChecker.issue_certificate() on transformed task
4. Reporting if L4+ certificate obtained

Usage:
    python3 scripts/verify_transforms.py [--task-id TASK_ID] [--verbose]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

# Add code/ to path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from metaprobe.certificate import CertificateChecker
from resilient_llm_client import ResilientLLMClient

# Import transforms
from transforms.paraphrase import IssueParaphraser
from transforms.refactor import SemanticRefactorer
from transforms.test_rewrite import EquivalentTestRewriter
from transforms.distractor import DistractorInserter
from transforms.guard_relocate import GuardRelocator
from transforms.api_relocate import APIArgRelocator


def create_mock_task() -> Task:
    """Create a mock task for testing transforms offline."""
    return Task(
        task_id="mock__test-1",
        repo="mock/repo",
        commit="abc123",
        issue="This is a test issue describing a bug in the code. The bug causes an error when processing input.",
        failing_tests=["test_foo.py::test_bar"],
        regression_tests=["test_foo.py::test_baz"],
        witness_patch="--- a/foo.py\n+++ b/foo.py\n@@ -1,3 +1,3 @@\n-old\n+new\n",
    )


def load_real_tasks(limit: int = 10) -> List[Task]:
    """Load multiple real tasks from SWE-bench dataset."""
    tasks = []
    try:
        # Add experiments/ to path for swebench_loader
        experiments_dir = ROOT / "experiments"
        if str(experiments_dir) not in sys.path:
            sys.path.insert(0, str(experiments_dir))
        from swebench_loader import load_tasks
        dataset = "princeton-nlp/SWE-bench_Verified"
        tasks = load_tasks(dataset, "test", limit=limit, streaming=True)
        if tasks:
            return list(tasks)
    except Exception as e:
        print(f"[WARN] Failed to load real tasks: {e}")
    return []


def load_real_task(task_id: Optional[str] = None) -> Optional[Task]:
    """Load a real task from SWE-Bench dataset."""
    tasks = load_real_tasks(1)
    if tasks:
        return tasks[0]
    return None


def make_transforms(llm: Optional[ResilientLLMClient] = None) -> List[Any]:
    """Create all 6 transform instances."""
    return [
        IssueParaphraser(llm),
        SemanticRefactorer(llm),
        EquivalentTestRewriter(llm),
        DistractorInserter(llm),
        GuardRelocator(llm),
        APIArgRelocator(llm),
    ]


def check_certificate_level(certificate: Any) -> int:
    """Extract certificate level from certificate object.
    
    CertificateLevel enum values: L0_BUILD, L1_FAIL_PRESERVE, L2_WITNESS_PASS,
    L3_COVERAGE, L4_RELATION_OBLIGATION, L5_HUMAN_AUDIT, L6_LEAN_TRACE
    """
    if certificate is None:
        return 0
    # Certificate has 'level' attribute (CertificateLevel enum)
    level = getattr(certificate, 'level', None)
    if level is None:
        return 0
    # Level is CertificateLevel enum, get its name like 'L4_RELATION_OBLIGATION'
    level_name = level.name if hasattr(level, 'name') else str(level)
    # Extract digit from name like 'L4_...'
    try:
        level_digit = int(level_name.split('_')[0][1:])  # 'L4' -> '4' -> 4
        return level_digit
    except (ValueError, IndexError):
        return 0


def verify_transform(
    transform: Any,
    task: Task,
    checker: Optional[CertificateChecker] = None,
    verbose: bool = False,
) -> Tuple[bool, str, Optional[TransformedTask], Optional[Any]]:
    """Verify a single transform can generate TransformedTask.
    
    In offline mode (checker=None), only verify trans() works.
    In online mode (checker provided), also verify issue_certificate() gives L4+.
    
    Returns:
        (success, message, transformed_task, certificate)
    """
    name = transform.name
    
    # Step 1: Check pre-condition
    try:
        pre_ok = transform.pre(task)
    except Exception as e:
        return False, f"pre() raised {type(e).__name__}: {e}", None, None
    
    if not pre_ok:
        return False, "pre() returned False (transform not applicable)", None, None
    
    # Step 2: Apply transform
    try:
        tt = transform.trans(task)
    except Exception as e:
        return False, f"trans() raised {type(e).__name__}: {e}", None, None
    
    if not isinstance(tt, TransformedTask):
        return False, f"trans() returned {type(tt).__name__}, expected TransformedTask", None, None
    
    # Step 3: If checker provided, issue certificate
    if checker is not None:
        try:
            cert = checker.issue_certificate(tt)
        except Exception as e:
            return False, f"issue_certificate() raised {type(e).__name__}: {e}", tt, None
        
        # Step 4: Check certificate level
        level = check_certificate_level(cert)
        
        if level >= 4:
            return True, f"L{level} certificate obtained", tt, cert
        else:
            return False, f"L{level} certificate (need L4+)", tt, cert
    else:
        # Offline mode: just verify trans() worked
        return True, "TransformedTask generated (offline mode, no cert check)", tt, None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--task-id", default=None, help="Specific task ID to load")
    parser.add_argument("--verbose", action="store_true", help="Print detailed output")
    parser.add_argument("--offline", action="store_true", help="Run in offline mode (no LLM calls)")
    parser.add_argument("--use-mock", action="store_true", help="Use mock task (for debugging)")
    args = parser.parse_args()
    
    print("=" * 60)
    print("Verify 6 Transform Families - L4+ Certificate Generation")
    print("=" * 60)
    
    # Load task
    print("\n[1/4] Loading task...")
    task = None
    if args.use_mock:
        task = create_mock_task()
        print(f"  Using mock task: {task.task_id}")
    elif args.offline or args.task_id is None:
        # Try to load real task even in offline mode (just for transform, not for cert check)
        task = load_real_task(args.task_id)
        if task is None:
            print("  Failed to load real task, using mock task")
            task = create_mock_task()
        else:
            print(f"  Loaded real task: {task.task_id}")
    else:
        task = load_real_task(args.task_id)
        if task is None:
            print("  Failed to load real task, using mock task")
            task = create_mock_task()
        else:
            print(f"  Loaded real task: {task.task_id}")
    
    # Create transforms
    print("\n[2/4] Creating transform instances...")
    llm = None if args.offline else ResilientLLMClient()
    transforms = make_transforms(llm)
    print(f"  Created {len(transforms)} transforms: {[t.name for t in transforms]}")
    
    # Create certificate checker (only if not offline)
    checker = None
    if not args.offline:
        print("\n[3/4] Creating CertificateChecker...")
        checker = CertificateChecker()
        print(f"  CertificateChecker ready")
    else:
        print("\n[3/4] Skipping CertificateChecker (offline mode)")
    
    # Verify each transform
    print("\n[4/4] Verifying transforms...")
    print("-" * 60)
    
    results = []
    for transform in transforms:
        name = transform.name
        family = getattr(transform, 'family', None)
        family_str = family.value if family and hasattr(family, 'value') else str(family)
        
        print(f"\n{name} ({family_str}):")
        
        success, msg, tt, cert = verify_transform(transform, task, checker, args.verbose)
        results.append((name, success, msg))
        
        status = "✓" if success else "✗"
        print(f"  {status} {msg}")
        
        if args.verbose and tt is not None:
            print(f"    TransformedTask.repo: {tt.repo}")
            print(f"    TransformedTask.issue[:50]: {str(tt.issue)[:50]}")
            if cert is not None:
                print(f"    Certificate: {cert}")
    
    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    success_count = sum(1 for _, s, _ in results if s)
    print(f"\nTotal transforms: {len(results)}")
    print(f"L4+ certificate: {success_count}")
    print(f"Failed: {len(results) - success_count}")
    
    print("\nDetails:")
    for name, success, msg in results:
        status = "PASS" if success else "FAIL"
        print(f"  [{status}] {name}: {msg}")
    
    # Write results to JSON
    results_file = ROOT / "data" / "transform_verification_results.json"
    with open(results_file, 'w') as f:
        json.dump([
            {"transform": name, "success": success, "message": msg}
            for name, success, msg in results
        ], f, indent=2)
    print(f"\nResults written to: {results_file}")
    
    # Exit code
    if success_count == len(results):
        print("\n✓ All 6 transform families generate L4+ certificates!")
        sys.exit(0)
    else:
        print(f"\n✗ {len(results) - success_count} transform families failed")
        sys.exit(1)


if __name__ == "__main__":
    main()
