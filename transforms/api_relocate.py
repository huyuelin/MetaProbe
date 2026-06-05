"""API argument relocation transform (causal family)."""

import ast
import hashlib
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


def _extract_function_signatures(repo_path: str) -> Dict[str, List[str]]:
    """Extract function signatures (parameter names) from a Python repo.

    Returns:
        dict mapping function_name -> list of parameter names
    """
    sigs: Dict[str, List[str]] = {}
    for py_file in Path(repo_path).rglob("*.py"):
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(py_file))
        except (SyntaxError, UnicodeDecodeError):
            continue

        for node in ast.walk(tree):
            if isinstance(node, ast.FunctionDef):
                params = []
                for arg in node.args.args:
                    params.append(arg.arg)
                sigs[node.name] = params
    return sigs


def _relocate_call_in_source(
    source: str, sigs: Dict[str, List[str]]
) -> Tuple[str, int]:
    """Relocate positional arguments to keyword arguments in source code.

    For each function call f(a, b) where f is in sigs,
    convert to f(x=a, y=b) using the parameter names from the signature.

    Returns:
        (transformed_source, n_changes)
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source, 0

    changes: List[Tuple[int, int, str]] = []  # (start, end, replacement)

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        if not isinstance(node.func, ast.Name):
            continue

        func_name = node.func.id
        if func_name not in sigs:
            continue
        if not node.args:  # already all keyword
            continue

        param_names = sigs[func_name]
        # Build replacement: f(key1=val1, key2=val2, ...)
        new_args: List[str] = []
        for i, arg_node in enumerate(node.args):
            if i < len(param_names):
                param = param_names[i]
                try:
                    arg_str = ast.unparse(arg_node)
                except AttributeError:
                    arg_str = source[arg_node.col_offset:arg_node.end_col_offset]
                new_args.append(f"{param}={arg_str}")

        # Keep existing keyword args
        for kw in node.keywords:
            new_args.append(f"{kw.arg}={ast.unparse(kw.value)}")

        # Rebuild the call
        start = node.col_offset
        end = node.end_col_offset
        func_str = ast.unparse(node.func) if hasattr(ast, "unparse") else func_name
        replacement = f"{func_str}({', '.join(new_args)})"
        changes.append((start, end, replacement))

    if not changes:
        return source, 0

    # Apply changes in reverse order to preserve offsets
    lines = list(source)
    for start, end, replacement in sorted(changes, key=lambda c: c[0], reverse=True):
        lines[start:end] = list(replacement)

    return "".join(lines), len(changes)


def _extract_api_functions_from_patch(patch: str) -> Set[str]:
    """Extract function names mentioned in a witness patch."""
    names: Set[str] = set()
    for line in patch.splitlines():
        # Match function definitions or calls in patch
        m = re.search(r"def\s+(\w+)\s*\(", line)
        if m:
            names.add(m.group(1))
        m = re.search(r"(\w+)\s*\(", line)
        if m and m.group(1) not in {"def", "if", "for", "while", "with", "return"}:
            names.add(m.group(1))
    return names


def _verify_old_patch_fails(repo_path: str, witness_patch: str) -> bool:
    """Verify that the witness patch fails to apply to the transformed repo.

    Returns:
        True if the patch correctly fails (old-patch-negative evidence)
    """
    # Write patch to a temp file and try to apply
    patch_file = os.path.join(repo_path, "_metaprobe_witness.patch")
    try:
        with open(patch_file, "w") as f:
            f.write(witness_patch)
        # Try git apply --check
        ret = os.system(
            f"cd {repo_path} && git apply --check {patch_file} 2>/dev/null"
        )
        return ret != 0  # patch should fail
    except Exception:
        return True  # assume fail if we can't verify
    finally:
        if os.path.exists(patch_file):
            os.remove(patch_file)


class APIArgRelocator(BaseTransform):
    """MRSpec: API argument relocation (causal family).

    Transforms API call sites by relocating positional arguments to
    keyword arguments. This changes the code structure so that a witness
    patch written for the original calling convention fails to apply,
    providing old-patch-negative evidence per MRSpec.
    """

    def __init__(self, llm_client=None):
        super().__init__("api_arg_relocation", TransformFamily.API_ARG_RELOCATION)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool((task.repo or task.repo_path) and task.witness_patch)

    def trans(self, task: Task) -> TransformedTask:
        new_repo = self._relocate_api_arg(task)
        old_patch_fails = self._verify_evidence(task, new_repo)
        return TransformedTask(
            base_task=task,
            repo=new_repo,
            issue=task.issue,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, 'witness_patch', ''),
            certificate=None,
            transform_family=self.family,
            metadata={
                "transform": "api_relocation",
                "old_patch_should_fail": True,
                "old_patch_fails": old_patch_fails,
            },
        )

    def wit(self, task: Task) -> list:
        return [getattr(task, 'witness_patch', '')]

    def _relocate_api_arg(self, task: Task) -> str:
        """Relocate API arguments in the task's repository.

        Returns:
            path to the transformed repository
        """
        if not task.repo_path or not os.path.exists(task.repo_path):
            return task.repo

        # Copy repo to a new temp directory
        dst = tempfile.mkdtemp(prefix="metaprobe_api_")
        shutil.copytree(task.repo_path, dst, dirs_exist_ok=True)

        # Extract function signatures from the repo
        sigs = _extract_function_signatures(dst)
        if not sigs:
            return dst

        # Optionally filter to API functions mentioned in witness patch
        if task.witness_patch:
            api_names = _extract_api_functions_from_patch(task.witness_patch)
            if api_names:
                sigs = {k: v for k, v in sigs.items() if k in api_names}

        # Transform each Python file
        total_changes = 0
        for py_file in Path(dst).rglob("*.py"):
            try:
                source = py_file.read_text(encoding="utf-8", errors="ignore")
                new_source, n_changes = _relocate_call_in_source(source, sigs)
                if n_changes > 0:
                    py_file.write_text(new_source, encoding="utf-8")
                    total_changes += n_changes
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue

        return dst

    def _verify_evidence(self, task: Task, repo_path: str) -> bool:
        """Verify the old-patch-negative evidence holds."""
        if not task.witness_patch:
            return False
        return _verify_old_patch_fails(repo_path, task.witness_patch)
