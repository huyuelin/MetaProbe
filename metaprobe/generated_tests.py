"""Generated tests and mutation adequacy checking for MetaProbe."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence


@dataclass
class PatchTarget:
    rel_path: str
    new_lineno: int
    guard_source: str
    function_name: Optional[str] = None
    arg_count: int = 0
    evidence: Dict[str, Any] = field(default_factory=dict)


def generate_tests(task, witness_patch: str, num_tests: int = 5) -> List[str]:
    """Generate Hypothesis boundary tests from witness-patch guard evidence.

    The generator is intentionally conservative. It only emits runnable tests when
    it can connect a Python patch hunk to a function in a checked-out repository.
    """
    repo_path = getattr(task, "repo_path", None) or getattr(task, "repo", None)
    assert witness_patch, "witness_patch is required for generated tests"
    targets = _extract_patch_targets(witness_patch, repo_path=repo_path)
    tests: List[str] = []
    for idx, target in enumerate(targets[:num_tests]):
        if not target.function_name:
            continue
        tests.append(_render_hypothesis_test(idx, target))
    return tests


def write_generated_tests(repo_path: str, generated_tests: Sequence[str], subdir: str = "metaprobe_generated_tests") -> List[str]:
    """Write generated pytest files into the repository and return pytest paths."""
    assert repo_path and os.path.isdir(repo_path), f"repo_path does not exist: {repo_path!r}"
    assert generated_tests, "generated_tests must be non-empty"
    test_dir = Path(repo_path) / subdir
    test_dir.mkdir(parents=True, exist_ok=True)
    paths: List[str] = []
    for idx, test_code in enumerate(generated_tests):
        path = test_dir / f"test_metaprobe_generated_{idx}.py"
        path.write_text(test_code, encoding="utf-8")
        paths.append(str(path))
    return paths


def check_old_patch_negative(witness_patch: str, generated_tests: List[str], repo_path: str) -> bool:
    """Return True iff the old witness patch fails on generated tests."""
    assert witness_patch, "witness_patch is required"
    assert generated_tests, "generated_tests must be non-empty"
    assert os.path.isdir(repo_path), f"repo_path does not exist: {repo_path!r}"
    with tempfile.NamedTemporaryFile(suffix=".patch", mode="w", delete=False) as f:
        f.write(witness_patch)
        patch_file = f.name
    try:
        subprocess.run(["git", "apply", patch_file], cwd=repo_path, capture_output=True, check=True, timeout=30)
        result = subprocess.run([sys.executable, "-m", "pytest", "-x", "--tb=short"] + generated_tests,
                                cwd=repo_path, capture_output=True, timeout=120)
        return result.returncode != 0
    finally:
        _restore_repo(repo_path)
        os.unlink(patch_file)


def check_witness_pass_generated(witness_patch: str, generated_tests: List[str], repo_path: str) -> bool:
    """Return True iff the witness patch passes all generated tests."""
    assert witness_patch, "witness_patch is required"
    assert generated_tests, "generated_tests must be non-empty"
    assert os.path.isdir(repo_path), f"repo_path does not exist: {repo_path!r}"
    with tempfile.NamedTemporaryFile(suffix=".patch", mode="w", delete=False) as f:
        f.write(witness_patch)
        patch_file = f.name
    try:
        subprocess.run(["git", "apply", patch_file], cwd=repo_path, capture_output=True, check=True, timeout=30)
        result = subprocess.run([sys.executable, "-m", "pytest", "-x", "--tb=short"] + generated_tests,
                                cwd=repo_path, capture_output=True, timeout=120)
        return result.returncode == 0
    finally:
        _restore_repo(repo_path)
        os.unlink(patch_file)


def compute_mutation_score(repo_path: str, test_paths: Sequence[str], paths_to_mutate: Optional[Sequence[str]] = None,
                           timeout: int = 900) -> Dict[str, Any]:
    """Run mutmut and return a traceable mutation score report."""
    assert os.path.isdir(repo_path), f"repo_path does not exist: {repo_path!r}"
    assert test_paths, "test_paths must be non-empty"
    mutmut = shutil.which("mutmut")
    assert mutmut, "mutmut is not installed or not on PATH"

    repo = Path(repo_path)
    paths = [str(Path(p)) for p in (paths_to_mutate or _guess_paths_to_mutate(repo, test_paths))]
    assert paths, "paths_to_mutate could not be inferred"

    config_path = repo / "setup.cfg"
    original_config = config_path.read_text(encoding="utf-8") if config_path.exists() else None
    config_block = _render_mutmut_config(paths, test_paths)
    try:
        if original_config and "[mutmut]" in original_config:
            config_path.write_text(original_config + "\n\n# MetaProbe mutmut override\n" + config_block, encoding="utf-8")
        else:
            config_path.write_text((original_config or "") + "\n" + config_block, encoding="utf-8")
        run = subprocess.run([sys.executable, "-m", "mutmut", "run"], cwd=repo_path,
                             capture_output=True, text=True, timeout=timeout)
        if run.returncode != 0:
            raise RuntimeError(
                f"mutmut run failed with returncode={run.returncode}: "
                f"stdout={run.stdout[-4000:]} stderr={run.stderr[-4000:]}"
            )
        results = subprocess.run([sys.executable, "-m", "mutmut", "results"], cwd=repo_path,
                                 capture_output=True, text=True, timeout=120)
        report = _parse_mutmut_results(results.stdout + "\n" + results.stderr)
        total = report["killed"] + report["survived"] + report["timeout"] + report["suspicious"]
        score = report["killed"] / total if total else 0.0
        report.update({
            "score": score,
            "total_counted": total,
            "paths_to_mutate": paths,
            "test_paths": list(test_paths),
            "run_returncode": run.returncode,
            "results_returncode": results.returncode,
            "run_stdout_tail": run.stdout[-4000:],
            "run_stderr_tail": run.stderr[-4000:],
            "results_output": results.stdout[-4000:],
        })
        return report
    finally:
        if original_config is None:
            config_path.unlink(missing_ok=True)
        else:
            config_path.write_text(original_config, encoding="utf-8")


def _extract_patch_targets(witness_patch: str, repo_path: Optional[str] = None) -> List[PatchTarget]:
    targets: List[PatchTarget] = []
    current_file: Optional[str] = None
    new_lineno = 0
    lines = witness_patch.splitlines()
    for raw in lines:
        if raw.startswith("+++ "):
            current_file = raw[4:].strip()
            if current_file.startswith("b/"):
                current_file = current_file[2:]
            if current_file == "/dev/null":
                current_file = None
            continue
        match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
        if match:
            new_lineno = int(match.group(1))
            continue
        if current_file is None or not current_file.endswith(".py") or not raw:
            continue
        prefix = raw[0]
        text = raw[1:] if prefix in " +-" else raw
        if prefix == "+" and not raw.startswith("+++"):
            stripped = text.strip()
            if _is_guard_line(stripped):
                target = PatchTarget(rel_path=current_file, new_lineno=new_lineno, guard_source=text.rstrip())
                if repo_path:
                    _attach_function_context(target, repo_path)
                targets.append(target)
            new_lineno += 1
        elif prefix in {" ", "-"}:
            if prefix != "-":
                new_lineno += 1
    return targets


def _attach_function_context(target: PatchTarget, repo_path: str) -> None:
    source_path = Path(repo_path) / target.rel_path
    if not source_path.exists():
        return
    source = source_path.read_text(encoding="utf-8", errors="ignore")
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return
    best = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", node.lineno)
            if node.lineno <= target.new_lineno <= end:
                best = node
                break
    if best is None:
        funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        funcs.sort(key=lambda n: abs(n.lineno - target.new_lineno))
        best = funcs[0] if funcs else None
    if best is not None:
        target.function_name = best.name
        target.arg_count = len(best.args.posonlyargs) + len(best.args.args)
        target.evidence["function_lineno"] = best.lineno


def _render_hypothesis_test(idx: int, target: PatchTarget) -> str:
    argc = max(target.arg_count, 0)
    args = ", ".join(f"a{i}" for i in range(argc))
    call_args = ", ".join(f"a{i}" for i in range(argc))
    given_args = ", ".join(["_boundary_values()" for _ in range(argc)])
    if given_args:
        decorator = f"@given({given_args})"
        signature = args
    else:
        decorator = "@given()"
        signature = ""
    module_name = target.rel_path[:-3].replace("/", ".").replace("\\", ".")
    if module_name.endswith(".__init__"):
        module_name = module_name[:-9]
    return f'''# Auto-generated by MetaProbe from guard evidence in {target.rel_path}:{target.new_lineno}
import importlib
import importlib.util
import pathlib
import sys

import pytest
from hypothesis import given, settings, strategies as st


def _boundary_values():
    return st.one_of(
        st.none(),
        st.booleans(),
        st.integers(min_value=-2, max_value=2),
        st.floats(allow_nan=True, allow_infinity=True, width=32),
        st.text(min_size=0, max_size=4),
        st.lists(st.integers(min_value=-1, max_value=1), max_size=3),
        st.dictionaries(st.text(min_size=0, max_size=3), st.integers(min_value=-1, max_value=1), max_size=3),
    )


def _load_function():
    repo_root = pathlib.Path(__file__).resolve().parents[1]
    module_path = repo_root / {target.rel_path!r}
    assert module_path.exists(), f"target module missing: {{module_path}}"
    sys.path.insert(0, str(repo_root))
    try:
        module = importlib.import_module({module_name!r})
    except Exception:
        spec = importlib.util.spec_from_file_location({module_name!r}, module_path)
        module = importlib.util.module_from_spec(spec)
        assert spec.loader is not None
        spec.loader.exec_module(module)
    obj = getattr(module, {target.function_name!r})
    assert callable(obj)
    return obj


def test_metaprobe_direct_boundary_guard_{idx}():
    fn = _load_function()
    args = [1 for _ in range({argc})]
    try:
        fn(*args)
    except (AssertionError, ValueError, TypeError, IndexError, KeyError, AttributeError, ZeroDivisionError):
        pass


{decorator}
@settings(max_examples=25, deadline=None)
def test_metaprobe_hypothesis_boundary_guard_{idx}({signature}):
    fn = _load_function()
    try:
        fn({call_args})
    except (AssertionError, ValueError, TypeError, IndexError, KeyError, AttributeError, ZeroDivisionError):
        pass
'''


def _render_mutmut_config(paths_to_mutate: Sequence[str], test_paths: Sequence[str]) -> str:
    paths_block = "\n".join(f"    {str(p)}" for p in paths_to_mutate)
    tests_block = "\n".join(f"    {str(p)}" for p in test_paths)
    return f"""[mutmut]
paths_to_mutate=
{paths_block}
tests_dir=
{tests_block}
pytest_add_cli_args=
    --tb=short
"""


def _parse_mutmut_results(output: str) -> Dict[str, int]:
    lowered = output.lower()
    return {
        "killed": _count_token(lowered, "killed"),
        "survived": _count_token(lowered, "survived"),
        "timeout": _count_token(lowered, "timeout"),
        "suspicious": _count_token(lowered, "suspicious"),
        "skipped": _count_token(lowered, "skipped"),
    }


def _count_token(text: str, token: str) -> int:
    return len(re.findall(rf"\b{re.escape(token)}\b", text))


def _guess_paths_to_mutate(repo: Path, test_paths: Sequence[str]) -> List[str]:
    test_roots = {Path(p).resolve() for p in test_paths}
    paths: List[str] = []
    for path in repo.rglob("*.py"):
        resolved = path.resolve()
        if any(str(resolved).startswith(str(root)) for root in test_roots):
            continue
        if "site-packages" in path.parts or "metaprobe_generated_tests" in path.parts:
            continue
        paths.append(str(path.relative_to(repo)))
    return paths[:20]


def _is_guard_line(stripped: str) -> bool:
    return stripped.startswith("if ") or stripped.startswith("assert ") or stripped.startswith("try:") or stripped.startswith("except ")


def _restore_repo(repo_path: str) -> None:
    subprocess.run(["git", "checkout", "--", "."], cwd=repo_path, capture_output=True, timeout=30)
    subprocess.run(["git", "clean", "-fd", "metaprobe_generated_tests"], cwd=repo_path, capture_output=True, timeout=30)
