"""Distractor insertion transform."""

import ast
import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


DISTRACTOR_BEGIN = "# DISTRACTOR_BEGIN"
DISTRACTOR_END = "# DISTRACTOR_END"
DISTRACTOR_FUNC_TEMPLATE = '''\
def _metaprobe_distractor_{idx}():
    """Certified distractor: provably unreachable."""
    if False:  # unreachable
        {content}
        return None
'''


def _parse_patch_modified_lines(patch: str) -> Dict[str, Set[int]]:
    """Extract modified line numbers from a unified diff patch.

    Returns:
        dict mapping file_path -> set of new line numbers (after patch)
    """
    result: Dict[str, Set[int]] = {}
    current_file: Optional[str] = None
    new_line = 0

    for line in patch.splitlines():
        # File header
        m = re.match(r"^\+\+\+ b/(.*)$", line)
        if m:
            current_file = m.group(1)
            if current_file not in result:
                result[current_file] = set()
            continue

        # Hunk header
        m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@", line)
        if m:
            new_line = int(m.group(1))
            continue

        if current_file is None:
            continue

        if line.startswith("+") and not line.startswith("+++"):
            result[current_file].add(new_line)
            new_line += 1
        elif line.startswith("-"):
            continue
        else:
            new_line += 1

    return result


def _find_uncovered_functions(
    repo_path: str, covered_files: Optional[Dict[str, Set[int]]] = None
) -> List[Tuple[str, str, int, int]]:
    """Find functions in the repo that are not covered by tests.

    Each entry: (file_rel_path, func_name, start_line, end_line)

    When covered_files is provided, a function is uncovered if none
    of its lines intersect the covered set.
    """
    uncovered = []
    repo = Path(repo_path)

    for py_file in repo.rglob("*.py"):
        rel_path = str(py_file.relative_to(repo))
        try:
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(source, filename=str(py_file))
        except (SyntaxError, UnicodeDecodeError):
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            # Skip private/ special methods
            if node.name.startswith("_") and node.name not in {"__init__"}:
                continue

            func_start = node.lineno
            func_end = node.end_lineno or node.lineno

            # Check if any line in this function is covered
            is_covered = False
            if covered_files and rel_path in covered_files:
                covered_set = covered_files[rel_path]
                for ln in range(func_start, func_end + 1):
                    if ln in covered_set:
                        is_covered = True
                        break

            if not is_covered:
                uncovered.append((rel_path, node.name, func_start, func_end))

    return uncovered


def _insert_distractor_in_file(
    file_path: Path, func_name: str, func_start: int, func_end: int
) -> bool:
    """Insert a certified distractor region into a Python file.

    Inserts an `if False:` dead-code block inside the target function.
    This is certified unreachable because the condition is a constant False.

    Returns:
        True if insertion succeeded
    """
    try:
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except (UnicodeDecodeError, OSError):
        return False

    # Find the function in the AST to get precise location
    try:
        source = "\n".join(lines)
        tree = ast.parse(source)
    except SyntaxError:
        return False

    target_func = None
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if node.name == func_name and node.lineno == func_start:
                target_func = node
                break

    if target_func is None:
        return False

    # Insert distractor after the function docstring or first line
    insert_line = target_func.lineno  # function def line
    # Find the line after the docstring
    body = target_func.body
    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Str):
        insert_line = body[0].end_lineno or (insert_line + 1)
    else:
        insert_line = insert_line  # insert after def line

    # Build distractor code
    indent = _get_indent(lines[target_func.lineno - 1])
    body_indent = indent + "    "
    distractor_lines = [
        "",
        f"{body_indent}{DISTRACTOR_BEGIN}",
        f"{body_indent}if False:  # certified unreachable",
        f"{body_indent}    _dummy = '{func_name}_distractor'",
        f"{body_indent}    _dummy = _dummy  # dead assignment",
        f"{body_indent}{DISTRACTOR_END}",
        "",
    ]

    # Insert into lines (1-indexed to 0-indexed)
    idx = insert_line  # already 0-indexed from list
    for dl in reversed(distractor_lines):
        lines.insert(idx, dl)

    file_path.write_text("\n".join(lines), encoding="utf-8")
    return True


def _get_indent(line: str) -> str:
    """Return the leading whitespace of a line."""
    return line[:len(line) - len(line.lstrip())]


def _verify_disjointness(
    distractor_file: str, distractor_start: int, distractor_end: int,
    patch_lines: Dict[str, Set[int]]
) -> bool:
    """Verify the distractor region is disjoint from the witness patch.

    Returns:
        True if disjoint (no overlap)
    """
    if distractor_file not in patch_lines:
        return True
    patch_set = patch_lines[distractor_file]
    distractor_set = set(range(distractor_start, distractor_end + 1))
    return len(patch_set & distractor_set) == 0


def _verify_unreachability(file_path: Path, distractor_start: int) -> bool:
    """Verify the distractor region is unreachable.

    Checks that the distractor is guarded by `if False:` or similar
    provably-dead condition.

    Returns:
        True if provably unreachable
    """
    try:
        lines = file_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    except (UnicodeDecodeError, OSError):
        return False

    # Look for the distractor block
    in_distractor = False
    for i, line in enumerate(lines):
        if DISTRACTOR_BEGIN in line:
            in_distractor = True
            continue
        if in_distractor and DISTRACTOR_END in line:
            return True
        if in_distractor:
            # Check for unreachability guard
            if re.search(r"^\s*if\s+False\b", line):
                return True
            # Also accept `if 0:` or `if None:`
            if re.search(r"^\s*if\s+(0|None)\s*:", line):
                return True

    return False


class DistractorInserter(BaseTransform):
    """MRSpec: distractor insertion (distractor family).

    Inserts certified distractor regions (provably unreachable code)
    that are disjoint from the witness patch. This provides
    distractor-family evidence per MRSpec.
    """

    def __init__(self, llm_client=None):
        super().__init__("distractor_insertion", TransformFamily.DISTRACTOR_INSERT)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool(task.repo or task.repo_path)

    def trans(self, task: Task) -> TransformedTask:
        distractor_info = self._insert_distractor(task)
        return TransformedTask(
            base_task=task,
            repo=task.repo,
            issue=task.issue,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, 'witness_patch', ''),
            certificate=None,
            transform_family=self.family,
            metadata={
                "transform": "distractor",
                "distractor_region": distractor_info.get("region", ""),
                "unreachable": distractor_info.get("unreachable", False),
                "disjoint": distractor_info.get("disjoint", False),
            },
        )

    def wit(self, task: Task) -> List[str]:
        return [getattr(task, 'witness_patch', '')]

    def _insert_distractor(self, task: Task) -> Dict[str, Any]:
        """Insert a certified distractor region into the task's repository.

        Returns:
            dict with keys: region (str), unreachable (bool), disjoint (bool)
        """
        repo_path = task.repo_path or task.repo
        if not repo_path or not os.path.exists(repo_path):
            return {"region": "logical_unused_helper.py", "unreachable": False, "disjoint": False}

        # Parse witness patch for disjointness check
        patch_lines: Dict[str, Set[int]] = {}
        if task.witness_patch:
            patch_lines = _parse_patch_modified_lines(task.witness_patch)

        # Find uncovered functions
        uncovered = _find_uncovered_functions(repo_path, covered_files=None)

        if not uncovered:
            # Fallback: insert in any function
            uncovered = _find_uncovered_functions(repo_path, covered_files={})

        if not uncovered:
            return {"region": "no_suitable_location", "unreachable": False, "disjoint": False}

        # Pick the first uncovered function
        rel_path, func_name, func_start, func_end = uncovered[0]
        target_file = Path(repo_path) / rel_path

        success = _insert_distractor_in_file(target_file, func_name, func_start, func_end)

        if not success:
            return {"region": rel_path, "unreachable": False, "disjoint": False}

        # Verify properties
        unreachable = _verify_unreachability(target_file, func_start)
        disjoint = _verify_disjointness(rel_path, func_start, func_end, patch_lines)

        region_str = f"{rel_path}:{func_name}"
        return {"region": region_str, "unreachable": unreachable, "disjoint": disjoint}
