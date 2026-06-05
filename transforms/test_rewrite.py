"""Equivalent test rewriting transform."""

import ast
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


_EQ_TEST_REWRITES: List[str] = [
    # Styles of equivalent rewrites (applied randomly)
    "rename_test",
    "add_redundant_assert",
    "reorder_asserts",
    "use_alternative_assert_style",
]


def _parse_test_identifier(test_id: str) -> Tuple[str, Optional[str]]:
    """Parse a test identifier into (file_path, test_name).

    Supports formats:
    - "test_file.py::test_name"
    - "module.test_name"
    - "test_name" (bare name)

    Returns:
        (file_path_or_module, test_name_or_None)
    """
    if "::" in test_id:
        parts = test_id.split("::", 1)
        return parts[0], parts[1]
    if "." in test_id:
        # module.style: "module.test_name"
        parts = test_id.rsplit(".", 1)
        return parts[0].replace(".", "/") + ".py", parts[1]
    # Bare name
    return "", test_id


def _find_test_file(repo_path: str, test_id: str) -> Optional[Path]:
    """Find the test file containing the given test identifier."""
    file_part, _ = _parse_test_identifier(test_id)

    if file_part:
        candidate = Path(repo_path) / file_part
        if candidate.exists():
            return candidate
        # Try with .py extension
        if not candidate.suffix:
            candidate = Path(str(candidate) + ".py")
            if candidate.exists():
                return candidate
    # Search for the test in all test files
    for py_file in Path(repo_path).rglob("test_*.py"):
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            if test_id in source:
                return py_file
        except (UnicodeDecodeError, OSError):
            continue
    return None


def _rename_test_func(source: str, old_name: str) -> Tuple[str, str]:
    """Rename a test function to an equivalent name.

    Returns:
        (new_source, new_name)
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source, old_name

    new_name = old_name + "_equiv"
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == old_name:
            node.name = new_name
            break

    try:
        new_source = ast.unparse(tree)
        return new_source, new_name
    except AttributeError:
        # ast.unparse not available
        return source.replace(f"def {old_name}(", f"def {new_name}("), new_name


def _add_redundant_assert(source: str, test_name: str) -> str:
    """Add a redundant assertion to a test function.

    Adds `assert True` at the end of the test (always passes,
    semantically equivalent).
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source

    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == test_name:
            # Add `assert True` as last statement
            true_assert = ast.parse("assert True").body[0]
            node.body.append(true_assert)
            break

    try:
        return ast.unparse(tree)
    except AttributeError:
        return source + "\nassert True\n"


def _reorder_assertions(source: str, test_name: str) -> str:
    """Reorder independent assertions within a test function.

    Swaps the order of the last two assertions if there are
    at least two assertions.
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source

    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef) or node.name != test_name:
            continue
        # Find assertion statements
        asserts = [i for i, n in enumerate(node.body) if isinstance(n, ast.Assert)]
        if len(asserts) >= 2:
            # Swap last two assertions
            i, j = asserts[-2], asserts[-1]
            node.body[i], node.body[j] = node.body[j], node.body[i]

    try:
        return ast.unparse(tree)
    except AttributeError:
        return source


def _rewrite_test_in_repo(
    repo_path: str, test_id: str
) -> Tuple[Optional[str], Optional[str]]:
    """Rewrite a test in the repo to an equivalent form.

    Returns:
        (new_test_id, new_test_file_path) or (None, None) on failure
    """
    test_file = _find_test_file(repo_path, test_id)
    if test_file is None:
        return None, None

    _, test_name = _parse_test_identifier(test_id)
    if test_name is None:
        # Use the first test function in the file
        try:
            source = test_file.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source)
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    test_name = node.name
                    break
        except (SyntaxError, UnicodeDecodeError):
            return None, None

    if test_name is None:
        return None, None

    try:
        source = test_file.read_text(encoding="utf-8", errors="ignore")
    except (UnicodeDecodeError, OSError):
        return None, None

    # Apply rewrites
    new_source, new_name = _rename_test_func(source, test_name)
    new_source = _add_redundant_assert(new_source, new_name)
    new_source = _reorder_assertions(new_source, new_name)

    # Write back
    try:
        test_file.write_text(new_source, encoding="utf-8")
    except OSError:
        return None, None

    # Build new test identifier
    if "::" in test_id:
        new_test_id = test_id.split("::")[0] + "::" + new_name
    else:
        new_test_id = new_name

    return new_test_id, str(test_file)


class EquivalentTestRewriter(BaseTransform):
    """MRSpec: equivalent test rewriting (invariant family).

    Rewrites tests to equivalent forms (renaming, reordering assertions,
    adding redundant assertions) that preserve semantics but change
    syntax. This provides invariant-family evidence per MRSpec.
    """

    def __init__(self, llm_client=None):
        super().__init__("eq_test_rewrite", TransformFamily.EQ_TEST_REWRITE)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool(task.failing_tests)

    def trans(self, task: Task) -> TransformedTask:
        rewritten = []
        rewrite_details = []
        for t in task.failing_tests:
            if task.repo_path and os.path.exists(task.repo_path):
                new_id, _ = _rewrite_test_in_repo(task.repo_path, t)
                if new_id:
                    rewritten.append(new_id)
                    rewrite_details.append({"original": t, "rewritten": new_id})
                else:
                    rewritten.append(t + "_rewritten")
            else:
                rewritten.append(t + "_rewritten")

        return TransformedTask(
            base_task=task,
            repo=task.repo,
            issue=task.issue,
            failing_tests=rewritten,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, 'witness_patch', ''),
            certificate=None,
            transform_family=self.family,
            metadata={
                "transform": "test_rewrite",
                "rewrites": rewrite_details if rewrite_details else None,
            },
        )

    def wit(self, task: Task) -> List[str]:
        return [getattr(task, 'witness_patch', '')]
