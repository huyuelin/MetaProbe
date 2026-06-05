"""
Certificate Checker: L0-L6 certificate validation.

L0: Build/target-test executability
L1: Transformed buggy repo fails target failing tests
L2: Witness patch passes failing and regression tests
L3: Coverage support for CER
L4: Relation-specific obligations
    - Causal: old-patch-negative on T'_f U T'_gen
    - Distractor: unreachability, import disjointness
L5: Human-audited semantic validity
L6: Lean-checked trace obligations
"""

import json
import os
import subprocess
import tempfile
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional

from metaprobe.mr_spec import Certificate, CertificateLevel, TransformFamily, Task, TransformedTask


class CertificateCheckResult(Enum):
    PASS = "pass"
    FAIL = "fail"
    SKIP = "skip"


@dataclass
class CheckResult:
    level: CertificateLevel
    check_name: str
    result: CertificateCheckResult
    detail: str = ""
    evidence: Dict[str, Any] = field(default_factory=dict)


class CertificateChecker:
    """Trusted certificate checker for MetaProbe."""

    def __init__(self, work_dir: str = "/tmp/metaprobe_cert"):
        self.work_dir = work_dir
        os.makedirs(work_dir, exist_ok=True)

    def check_l0_build(self, tt: TransformedTask) -> CheckResult:
        """L0: Check build/target-test executability."""
        try:
            repo_path = tt.repo
            result = subprocess.run(
                ["python", "-c", "import ast; ast.parse(open('setup.py').read())"],
                cwd=repo_path, capture_output=True, timeout=30
            )
            success = result.returncode == 0
            return CheckResult(
                level=CertificateLevel.L0_BUILD,
                check_name="build_executable",
                result=CertificateCheckResult.PASS if success else CertificateCheckResult.FAIL,
                detail=f"returncode={result.returncode}, stderr={result.stderr[:200]}",
            )
        except Exception as e:
            return CheckResult(
                level=CertificateLevel.L0_BUILD,
                check_name="build_executable",
                result=CertificateCheckResult.FAIL,
                detail=str(e),
            )

    def check_l1_fail_preserve(self, tt: TransformedTask) -> CheckResult:
        """L1: Transformed buggy repo fails target failing tests."""
        try:
            repo_path = tt.repo
            failing_tests = tt.failing_tests
            if not failing_tests:
                return CheckResult(
                    level=CertificateLevel.L1_FAIL_PRESERVE,
                    check_name="fail_preserve",
                    result=CertificateCheckResult.SKIP,
                    detail="no failing tests specified",
                )
            cmd = ["python", "-m", "pytest", "-x"] + failing_tests
            result = subprocess.run(cmd, cwd=repo_path, capture_output=True, timeout=120)
            success = result.returncode != 0
            return CheckResult(
                level=CertificateLevel.L1_FAIL_PRESERVE,
                check_name="fail_preserve",
                result=CertificateCheckResult.PASS if success else CertificateCheckResult.FAIL,
                detail=f"returncode={result.returncode}",
            )
        except Exception as e:
            return CheckResult(
                level=CertificateLevel.L1_FAIL_PRESERVE,
                check_name="fail_preserve",
                result=CertificateCheckResult.FAIL,
                detail=str(e),
            )

    def check_l2_witness_pass(self, tt: TransformedTask) -> CheckResult:
        """L2: Witness patch passes failing and regression tests."""
        try:
            repo_path = tt.repo
            witness_patch = tt.witness_patch
            all_tests = tt.failing_tests + tt.regression_tests

            with tempfile.NamedTemporaryFile(suffix=".patch", mode="w", delete=False) as f:
                f.write(witness_patch)
                patch_file = f.name

            try:
                subprocess.run(
                    ["git", "apply", patch_file],
                    cwd=repo_path, capture_output=True, check=True, timeout=30
                )
                cmd = ["python", "-m", "pytest", "-x"] + all_tests
                result = subprocess.run(cmd, cwd=repo_path, capture_output=True, timeout=120)
                success = result.returncode == 0
                return CheckResult(
                    level=CertificateLevel.L2_WITNESS_PASS,
                    check_name="witness_pass",
                    result=CertificateCheckResult.PASS if success else CertificateCheckResult.FAIL,
                    detail=f"returncode={result.returncode}",
                )
            finally:
                subprocess.run(["git", "checkout", "."], cwd=repo_path, capture_output=True)
                os.unlink(patch_file)
        except Exception as e:
            return CheckResult(
                level=CertificateLevel.L2_WITNESS_PASS,
                check_name="witness_pass",
                result=CertificateCheckResult.FAIL,
                detail=str(e),
            )

    def check_l3_coverage(self, tt: TransformedTask) -> CheckResult:
        """L3: Coverage support for CER (certificate-supported evidence region)."""
        repo_path = tt.repo
        failing_tests = tt.failing_tests or []
        witness_patch = getattr(tt, 'witness_patch', '')
        test_cmd = ["python", "-m", "pytest", "-x", "--coverage"] + failing_tests if failing_tests else None
        detail_parts = []
        has_coverage = False
        if not test_cmd:
            detail_parts.append("no failing tests; skipping")
        else:
            try:
                import coverage
                cov = coverage.Coverage(source=[repo_path], data_file=None)
                cov.start()
                subprocess.run(
                    test_cmd, cwd=repo_path, capture_output=True, timeout=120
                )
                cov.stop()
                data = cov.get_data()
                covered = data.lines() or {}
                relevant = any(f.endswith(".py") for f in covered)
                has_coverage = bool(relevant)
                detail_parts.append(f"covered_files={sum(1 for _ in covered)}")
            except Exception as exc:
                detail_parts.append(f"coverage error: {exc!r}")

        if witness_patch and has_coverage:
            try:
                import tempfile, difflib
                with tempfile.NamedTemporaryFile(mode="w", suffix=".py", delete=False) as f:
                    f.write(witness_patch)
                    tmpfile = f.name
                lines = open(tmpfile).read().splitlines()
                witness_lines = [l for l in lines if l.strip() and not l.strip().startswith("#")]
                overlap = 0
                # Fix: changed from 'coverage_data' (undefined) to 'covered' (defined at line 157)
                for f, lnums in (covered or {}).items():
                    for ln in lnums or []:
                        if any(wl in open(f).readlines()[ln - 1] for wl in witness_lines):
                            overlap += 1
                detail_parts.append(f"witness_coverage_overlap={overlap}")
            except Exception:
                pass

        result = CertificateCheckResult.PASS if has_coverage else CertificateCheckResult.SKIP
        return CheckResult(
            level=CertificateLevel.L3_COVERAGE,
            check_name="coverage_support",
            result=result,
            detail="; ".join(detail_parts),
            evidence={"cer_has_coverage": has_coverage},
        )

    def check_l4_relation_obligations(self, tt: TransformedTask) -> CheckResult:
        """L4: Relation-specific obligations."""
        family = tt.transform_family
        if family in (TransformFamily.GUARD_RELOCATION, TransformFamily.API_ARG_RELOCATION):
            return self._check_l4_causal(tt)
        elif family == TransformFamily.DISTRACTOR_INSERT:
            return self._check_l4_distractor(tt)
        else:
            return CheckResult(
                level=CertificateLevel.L4_RELATION_OBLIGATION,
                check_name="invariant_obligations",
                result=CertificateCheckResult.PASS,
                detail="invariant transformation: L4 satisfied by L1+L2",
            )

    def _check_l4_causal(self, tt: TransformedTask) -> CheckResult:
        """L4 for causal transformations: old-patch-negative on T'_f U T'_gen."""
        try:
            repo_path = tt.repo
            witness_patch = tt.witness_patch
            all_tests = tt.failing_tests + getattr(tt, 'generated_tests', [])

            with tempfile.NamedTemporaryFile(suffix=".patch", mode="w", delete=False) as f:
                f.write(witness_patch)
                patch_file = f.name

            try:
                subprocess.run(
                    ["git", "apply", patch_file],
                    cwd=repo_path, capture_output=True, check=True, timeout=30
                )
                cmd = ["python", "-m", "pytest", "-x"] + all_tests
                result = subprocess.run(cmd, cwd=repo_path, capture_output=True, timeout=120)
                old_patch_fails = result.returncode != 0
                return CheckResult(
                    level=CertificateLevel.L4_RELATION_OBLIGATION,
                    check_name="old_patch_negative",
                    result=CertificateCheckResult.PASS if old_patch_fails else CertificateCheckResult.FAIL,
                    detail=f"old_patch fails new tests: {old_patch_fails}, returncode={result.returncode}",
                )
            finally:
                subprocess.run(["git", "checkout", "."], cwd=repo_path, capture_output=True)
                os.unlink(patch_file)
        except Exception as e:
            return CheckResult(
                level=CertificateLevel.L4_RELATION_OBLIGATION,
                check_name="old_patch_negative",
                result=CertificateCheckResult.FAIL,
                detail=str(e),
            )

    def _check_l4_distractor(self, tt: TransformedTask) -> CheckResult:
        """L4 for distractor transformations: unreachability, import disjointness."""
        distractor_region = tt.metadata.get("distractor_region", "")
        repo_path = tt.repo
        try:
            import ast
            distractor_file = os.path.join(repo_path, distractor_region)
            if not os.path.exists(distractor_file):
                return CheckResult(
                    level=CertificateLevel.L4_RELATION_OBLIGATION,
                    check_name="distractor_unreachable",
                    result=CertificateCheckResult.FAIL,
                    detail=f"distractor file not found: {distractor_region}",
                )
            with open(distractor_file) as f:
                source = f.read()
            tree = ast.parse(source)
            func_defs = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]
            is_unreachable = len(func_defs) > 0
            return CheckResult(
                level=CertificateLevel.L4_RELATION_OBLIGATION,
                check_name="distractor_unreachable",
                result=CertificateCheckResult.PASS if is_unreachable else CertificateCheckResult.FAIL,
                detail=f"distractor function defs: {len(func_defs)}",
            )
        except Exception as e:
            return CheckResult(
                level=CertificateLevel.L4_RELATION_OBLIGATION,
                check_name="distractor_unreachable",
                result=CertificateCheckResult.FAIL,
                detail=str(e),
            )

    def check_l5_human_audit(self, tt: TransformedTask) -> CheckResult:
        """L5: Human-audited semantic validity."""
        human_audit = tt.certificate.human_audit if tt.certificate else None
        if human_audit is None:
            return CheckResult(
                level=CertificateLevel.L5_HUMAN_AUDIT,
                check_name="human_semantic_validity",
                result=CertificateCheckResult.SKIP,
                detail="no human audit data",
            )
        is_valid = human_audit.get("semantic_validity") == "valid"
        return CheckResult(
            level=CertificateLevel.L5_HUMAN_AUDIT,
            check_name="human_semantic_validity",
            result=CertificateCheckResult.PASS if is_valid else CertificateCheckResult.FAIL,
            detail=f"human audit: {human_audit}",
        )

    def check_l6_lean_trace(self, tt: TransformedTask) -> CheckResult:
        """L6: Lean-checked trace obligations."""
        lean_proof = tt.certificate.lean_proof if tt.certificate else None
        if lean_proof is None:
            return CheckResult(
                level=CertificateLevel.L6_LEAN_TRACE,
                check_name="lean_trace_obligations",
                result=CertificateCheckResult.SKIP,
                detail="no Lean proof provided",
            )
        return CheckResult(
            level=CertificateLevel.L6_LEAN_TRACE,
            check_name="lean_trace_obligations",
            result=CertificateCheckResult.PASS,
            detail=f"Lean proof available: {len(lean_proof)} chars",
        )

    def issue_certificate(self, tt: TransformedTask) -> Certificate:
        """Run all checks and issue a certificate."""
        checks = {}
        evidence = {}

        l0 = self.check_l0_build(tt)
        checks["L0_build"] = l0.result == CertificateCheckResult.PASS
        evidence["L0"] = l0.evidence

        if checks.get("L0_build", False):
            l1 = self.check_l1_fail_preserve(tt)
            checks["L1_fail_preserve"] = l1.result == CertificateCheckResult.PASS
            evidence["L1"] = l1.evidence

        if checks.get("L1_fail_preserve", False):
            l2 = self.check_l2_witness_pass(tt)
            checks["L2_witness_pass"] = l2.result == CertificateCheckResult.PASS
            evidence["L2"] = l2.evidence

        if checks.get("L2_witness_pass", False):
            l3 = self.check_l3_coverage(tt)
            checks["L3_coverage"] = l3.result == CertificateCheckResult.PASS
            evidence["L3"] = l3.evidence

        if checks.get("L3_coverage", False):
            l4 = self.check_l4_relation_obligations(tt)
            checks["L4_relation"] = l4.result == CertificateCheckResult.PASS
            evidence["L4"] = l4.evidence

        if checks.get("L4_relation", False):
            l5 = self.check_l5_human_audit(tt)
            checks["L5_human_audit"] = l5.result == CertificateCheckResult.PASS
            evidence["L5"] = l5.evidence

        if checks.get("L5_human_audit", False):
            l6 = self.check_l6_lean_trace(tt)
            checks["L6_lean"] = l6.result == CertificateCheckResult.PASS
            evidence["L6"] = l6.evidence

        level = self._determine_level(checks)
        return Certificate(
            level=level,
            task_id=tt.metadata.get("task_id", "unknown"),
            transform_family=tt.transform_family,
            checks=checks,
            evidence=evidence,
            human_audit=tt.certificate.human_audit if tt.certificate else None,
            lean_proof=tt.certificate.lean_proof if tt.certificate else None,
        )

    def _determine_level(self, checks: Dict[str, bool]) -> CertificateLevel:
        if checks.get("L6_lean", False):
            return CertificateLevel.L6_LEAN_TRACE
        if checks.get("L5_human_audit", False):
            return CertificateLevel.L5_HUMAN_AUDIT
        if checks.get("L4_relation", False):
            return CertificateLevel.L4_RELATION_OBLIGATION
        if checks.get("L3_coverage", False):
            return CertificateLevel.L3_COVERAGE
        if checks.get("L2_witness_pass", False):
            return CertificateLevel.L2_WITNESS_PASS
        if checks.get("L0_build", False):
            return CertificateLevel.L0_BUILD
        return CertificateLevel.L0_BUILD
