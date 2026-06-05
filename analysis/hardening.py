"""Hardening transforms for MetaProbe.

Applies defensive code transformations that make repair tasks
more challenging for LLMs while preserving the ground-truth fix.
"""

import ast
import random
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

HARDENING_BUDGET_DEFAULT = 3
DEAD_CODE_PROB_DEFAULT = 0.5
VARIABLE_RENAME_PROB_DEFAULT = 0.5
ASSERTION_ADD_PROB_DEFAULT = 0.3


# ---------------------------------------------------------------------------
# Dead code insertion (distractor hardening)
# ---------------------------------------------------------------------------

def insert_dead_code(source, region_id=None, guard="if False:"):
    """Insert a dead code block guarded by `if False`."""
    if region_id is None:
        region_id = f"__dead_{abs(hash(source)) % 10000}__"
    dead_block = (
        f"\n    {guard}  # HARDENED:{region_id}\n"
        f"    _dummy = 42\n"
        f"    # end region:{region_id}\n"
    )
    lines = source.splitlines(keepends=True)
    mid = len(lines) // 2
    lines.insert(mid, dead_block)
    return "".join(lines)


def insert_multiple_dead_regions(source, count=2):
    """Insert multiple dead code regions."""
    result = source
    for i in range(count):
        result = insert_dead_code(result, region_id=f"region_{i}")
    return result


# ---------------------------------------------------------------------------
# Variable renaming
# ---------------------------------------------------------------------------

class _HardenRename(ast.NodeTransformer):
    def __init__(self, seed=42):
        self.rng = random.Random(seed)
        self.rename_map = {}
        self._candidates = (
            [f"val_{i}" for i in range(20)]
            + [f"tmp_{i}" for i in range(20)]
            + [f"var_{i}" for i in range(20)]
        )

    def _obfuscate(self, name):
        if name in self.rename_map:
            return self.rename_map[name]
        if name.startswith("__") or name in ("self", "cls"):
            return name
        candidate = self.rng.choice(self._candidates)
        self.rename_map[name] = candidate
        return candidate

    def visit_Assign(self, node):
        for target in node.targets:
            if isinstance(target, ast.Name):
                target.id = self._obfuscate(target.id)
        self.generic_visit(node)
        return node


def rename_variables_obfuscated(source, seed=42):
    """Rename variables to less meaningful names."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return source
    renamer = _HardenRename(seed=seed)
    new_tree = renamer.visit(tree)
    return ast.unparse(new_tree)


# ---------------------------------------------------------------------------
# Assertion inflation
# ---------------------------------------------------------------------------

def add_confusing_assertions(source, count=2):
    """Add assertions that are always true."""
    lines = source.splitlines(keepends=False)
    result_lines = []
    rng = random.Random(abs(hash(source)) % (2 ** 32))
    # Safe sample: ensure we don't sample more than available
    n_insert = min(count, max(0, len(lines)))
    insertions = sorted(rng.sample(range(len(lines)), n_insert)) if n_insert else []

    for i, line in enumerate(lines):
        result_lines.append(line)
        if i in insertions:
            indent = line[:len(line) - len(line.lstrip())]
            result_lines.append(f"{indent}assert True  # HARDENED: always True")
    return "\n".join(result_lines)


# ---------------------------------------------------------------------------
# Control-flow noise
# ---------------------------------------------------------------------------

def add_dead_else_branches(source, count=1):
    """Add no-op else branches after if statements."""
    lines = source.splitlines(keepends=False)
    result_lines = []
    rng = random.Random(abs(hash(source)) % (2 ** 32))
    remaining = count
    for line in lines:
        result_lines.append(line)
        stripped = line.strip()
        if stripped.startswith("if ") and remaining > 0 and rng.random() < 1.0:
            indent = line[:len(line) - len(line.lstrip())]
            result_lines.append(f"{indent}else:")
            result_lines.append(f"{indent}    pass  # HARDENED: dead branch")
            remaining -= 1
    return "\n".join(result_lines)


# ---------------------------------------------------------------------------
# Main hardening orchestration
# ---------------------------------------------------------------------------

def apply_hardening(task, budget=HARDENING_BUDGET_DEFAULT, seed=42, config=None):
    """Apply hardening transforms to a task."""
    if config is None:
        config = {
            "dead_code_prob": DEAD_CODE_PROB_DEFAULT,
            "rename_prob": VARIABLE_RENAME_PROB_DEFAULT,
            "assert_prob": ASSERTION_ADD_PROB_DEFAULT,
        }
    rng = random.Random(seed)
    source = task.repo

    transforms_applied = []

    if rng.random() < config.get("dead_code_prob", 0.5):
        source = insert_dead_code(source, region_id=f"seed_{seed}")
        transforms_applied.append("dead_code")

    if rng.random() < config.get("rename_prob", 0.5):
        source = rename_variables_obfuscated(source, seed=seed + 1)
        transforms_applied.append("rename_obfuscated")

    if rng.random() < config.get("assert_prob", 0.3):
        source = add_confusing_assertions(source, count=2)
        transforms_applied.append("confusing_assertions")

    return TransformedTask(
        base_task=task,
        repo=source,
        issue=task.issue,
        failing_tests=task.failing_tests,
        regression_tests=task.regression_tests,
        witness_patch=task.witness_patch,
        certificate=None,
        transform_family=TransformFamily.SEMANTIC_REFACTOR,
        metadata={
            "hardening:transforms": ",".join(transforms_applied),
            "hardening:seed": str(seed),
        },
    )


def apply_hardening_pipeline(task, num_variants=3, base_seed=42):
    """Generate multiple hardened variants."""
    variants = []
    for i in range(num_variants):
        variant = apply_hardening(
            task,
            budget=min(i + 1, HARDENING_BUDGET_DEFAULT),
            seed=base_seed + i * 1000,
        )
        variants.append(variant)
    return variants


# ---------------------------------------------------------------------------
# Strength measurement
# ---------------------------------------------------------------------------

def hardening_strength(tt):
    """Measure how 'hardened' a task is."""
    transforms_str = tt.metadata.get("hardening:transforms", "")
    if not transforms_str:
        return 0.0
    all_transforms = ["dead_code", "rename_obfuscated", "confusing_assertions"]
    applied = transforms_str.split(",")
    score = len(applied) / len(all_transforms)
    return min(1.0, score)


def is_hardened(tt):
    """Check if a task has been hardened."""
    return tt.metadata.get("hardening:transforms", "") != ""


def harden_repo_file(repo_path, output_path=None, seed=42):
    """Harden a repository file on disk."""
    path = Path(repo_path)
    if not path.exists():
        raise FileNotFoundError(f"Repo file not found: {repo_path}")

    source = path.read_text()

    class _MinimalTask:
        def __init__(self, repo_source):
            self.repo = repo_source
            self.issue = ""
            self.failing_tests = []
            self.regression_tests = []
            self.witness_patch = None

    task = _MinimalTask(source)
    result = apply_hardening(task, seed=seed)

    output = output_path or str(path) + ".hardened"
    Path(output).write_text(result.repo)
    return output
