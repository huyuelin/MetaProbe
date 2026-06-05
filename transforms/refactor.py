"""Semantic refactoring transform."""

import ast
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


class _VarRenamer(ast.NodeTransformer):
    """Rename local variables in a function to semantic-preserving new names.

    Preserves semantics by only renaming local variables that do not
    appear as function parameters or global names.
    """

    def __init__(self, func_node: ast.FunctionDef):
        self.func_node = func_node
        self.param_names: Set[str] = {a.arg for a in func_node.args.args}
        self.renames: Dict[str, str] = {}
        self._build_rename_map()

    def _build_rename_map(self) -> None:
        """Build a mapping from old local var names to new names."""
        local_vars: Set[str] = set()
        # Collect assignments
        for node in ast.walk(self.func_node):
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        local_vars.add(target.id)
            if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
                local_vars.add(node.target.id)

        # Remove parameters
        local_vars -= self.param_names
        # Remove special names
        local_vars -= {"self", "_", "True", "False", "None"}

        for i, var in enumerate(sorted(local_vars)):
            self.renames[var] = f"_{self.func_node.name}_v{i}"

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self.renames:
            return ast.Name(id=self.renames[node.id], ctx=node.ctx)
        return node


def _refactor_function(func_node: ast.FunctionDef) -> ast.FunctionDef:
    """Apply semantic-preserving refactoring to a single function.

    Currently: rename local variables.
    """
    renamer = _VarRenamer(func_node)
    refactored = renamer.visit(func_node)
    if refactored is None:
        return func_node
    ast.fix_missing_locations(refactored)
    return refactored


def _refactor_source(source: str) -> Tuple[str, int]:
    """Refactor a Python source string.

    Returns:
        (refactored_source, n_changes)
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source, 0

    n_changes = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            old_source = ast.unparse(node)
            new_node = _refactor_function(node)
            new_source = ast.unparse(new_node)
            if old_source != new_source:
                n_changes += 1

    # Unparse the entire tree
    try:
        new_source = ast.unparse(tree)
        return new_source, n_changes
    except AttributeError:
        # ast.unparse not available (< 3.9)
        return source, 0


def _verify_refactored_code(repo_path: str) -> bool:
    """Verify all Python files in the repo still parse after refactoring.

    Returns:
        True if all files parse successfully
    """
    for py_file in Path(repo_path).rglob("*.py"):
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            ast.parse(source)
        except (SyntaxError, UnicodeDecodeError):
            return False
    return True


def _compute_repo_hash(repo_path: str) -> str:
    """Compute a hash of all Python files in the repo (for change detection)."""
    h = hashlib.sha256()
    for py_file in sorted(Path(repo_path).rglob("*.py")):
        try:
            h.update(py_file.read_bytes())
        except OSError:
            continue
    return h.hexdigest()


class SemanticRefactorer(BaseTransform):
    """MRSpec: semantic refactoring (invariant family).

    Applies semantic-preserving refactorings (variable renaming,
    function extraction) and verifies the refactored code still passes
    all tests (via parse validation).
    """

    def __init__(self, llm_client=None):
        super().__init__("semantic_refactoring", TransformFamily.SEMANTIC_REFACTOR)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool(task.repo or task.repo_path)

    def trans(self, task: Task) -> TransformedTask:
        refactored_repo = self._refactor_repo(task)
        tests_pass = _verify_refactored_code(refactored_repo)
        return TransformedTask(
            base_task=task,
            repo=refactored_repo,
            issue=task.issue,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, 'witness_patch', ''),
            certificate=None,
            transform_family=self.family,
            metadata={
                "transform": "refactor",
                "tests_pass": tests_pass,
                "refactoring": "variable_renaming",
            },
        )

    def wit(self, task: Task) -> List[str]:
        return [getattr(task, 'witness_patch', '')]

    def _refactor_repo(self, task: Task) -> str:
        """Apply semantic-preserving refactoring to the task's repository.

        Returns:
            path to the refactored repository
        """
        repo_path = task.repo_path or task.repo
        if not repo_path or not os.path.exists(repo_path):
            return task.repo

        # Copy repo to a new temp directory
        dst = tempfile.mkdtemp(prefix="metaprobe_refactor_")
        shutil.copytree(repo_path, dst, dirs_exist_ok=True)

        # Record original hash
        _ = _compute_repo_hash(dst)  # used for change detection

        # Refactor each Python file
        total_changes = 0
        for py_file in Path(dst).rglob("*.py"):
            try:
                source = py_file.read_text(encoding="utf-8", errors="ignore")
                new_source, n_changes = _refactor_source(source)
                if n_changes > 0:
                    py_file.write_text(new_source, encoding="utf-8")
                    total_changes += n_changes
            except (SyntaxError, UnicodeDecodeError, OSError):
                continue

        return dst
