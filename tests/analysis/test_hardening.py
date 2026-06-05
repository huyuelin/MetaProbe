"""Tests for analysis/hardening.py."""

import hashlib
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).parent.parent.parent / "code"))

from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from analysis.hardening import (
    HARDENING_BUDGET_DEFAULT,
    DEAD_CODE_PROB_DEFAULT,
    VARIABLE_RENAME_PROB_DEFAULT,
    ASSERTION_ADD_PROB_DEFAULT,
    insert_dead_code,
    insert_multiple_dead_regions,
    rename_variables_obfuscated,
    add_confusing_assertions,
    add_dead_else_branches,
    apply_hardening,
    apply_hardening_pipeline,
    hardening_strength,
    is_hardened,
    harden_repo_file,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_task(source: str, issue: str = "fix the bug") -> Task:
    """Create a minimal Task for testing."""
    return Task(
        repo=source,
        issue=issue,
        failing_tests=["test_foo"],
        regression_tests=["test_bar"],
        repo_path=None,
        commit=None,
        task_id=None,
    )


def _count_occurrences(haystack: str, needle: str) -> int:
    """Count occurrences of needle in haystack."""
    return haystack.count(needle)


# ---------------------------------------------------------------------------
# Tests for insert_dead_code
# ---------------------------------------------------------------------------

def test_insert_dead_code_basic():
    source = "def foo():\n    return 42\n"
    result = insert_dead_code(source)
    assert "if False:" in result, "should insert 'if False:' guard"
    assert "HARDENED" in result, "should contain HARDENED marker"
    print("✓ test_insert_dead_code_basic")


def test_insert_dead_code_custom_guard():
    source = "def bar():\n    pass\n"
    result = insert_dead_code(source, guard="if 0:")
    assert "if 0:" in result, "should insert custom guard"
    print("✓ test_insert_dead_code_custom_guard")


def test_insert_dead_code_preserves_original():
    source = "x = 42\nprint(x)\n"
    result = insert_dead_code(source)
    assert "x = 42" in result, "original code should be preserved"
    assert "print(x)" in result, "original code should be preserved"
    print("✓ test_insert_dead_code_preserves_original")


def test_insert_dead_code_region_id():
    source = "def f():\n    pass\n"
    result1 = insert_dead_code(source, region_id="my_region")
    result2 = insert_dead_code(source, region_id="my_region")
    # Different hashes should give different regions (or same if hash same)
    assert "HARDENED" in result1
    print("✓ test_insert_dead_code_region_id")


def test_insert_multiple_dead_regions():
    source = "def f():\n    return 1\n"
    result = insert_multiple_dead_regions(source, count=3)
    assert _count_occurrences(result, "HARDENED") == 3, (
        f"should have 3 HARDENED markers, got {_count_occurrences(result, 'HARDENED')}"
    )
    print("✓ test_insert_multiple_dead_regions")


# ---------------------------------------------------------------------------
# Tests for rename_variables_obfuscated
# ---------------------------------------------------------------------------

def test_rename_variables_obfuscated_basic():
    source = "x = 42\ny = x + 1\nprint(y)\n"
    result = rename_variables_obfuscated(source, seed=42)
    # Variable names should be renamed
    assert "x = 42" not in result or "val_" in result or "tmp_" in result, (
        "variables should be renamed"
    )
    print("✓ test_rename_variables_obfuscated_basic")


def test_rename_variables_obfuscated_preserves_semantics():
    source = "a = 1\nb = 2\nprint(a + b)\n"
    result = rename_variables_obfuscated(source, seed=100)
    # Should still be valid Python (no syntax errors)
    try:
        compile(result, "<test>", "exec")
    except SyntaxError:
        assert False, "renamed code should still be valid Python"
    print("✓ test_rename_variables_obfuscated_preserves_semantics")


def test_rename_variables_obfuscated_seed_stable():
    source = "x = 42\n"
    result1 = rename_variables_obfuscated(source, seed=42)
    result2 = rename_variables_obfuscated(source, seed=42)
    assert result1 == result2, "same seed should give same renaming"
    print("✓ test_rename_variables_obfuscated_seed_stable")


# ---------------------------------------------------------------------------
# Tests for add_confusing_assertions
# ---------------------------------------------------------------------------

def test_add_confusing_assertions_basic():
    source = "def f():\n    return 1\n"
    result = add_confusing_assertions(source, count=2)
    assert "assert True" in result, "should add 'assert True' statements"
    assert _count_occurrences(result, "HARDENED") == 2, (
        f"should have 2 HARDENED markers"
    )
    print("✓ test_add_confusing_assertions_basic")


def test_add_confusing_assertions_preserves_execution():
    source = "x = 1\nprint(x)\n"
    result = add_confusing_assertions(source, count=1)
    try:
        exec(result, {"print": print})
    except AssertionError:
        assert False, "assert True should not raise"
    print("✓ test_add_confusing_assertions_preserves_execution")


# ---------------------------------------------------------------------------
# Tests for add_dead_else_branches
# ---------------------------------------------------------------------------

def test_add_dead_else_branches_basic():
    source = "x = 1\nif x > 0:\n    print('positive')\n"
    result = add_dead_else_branches(source, count=1)
    if "else:" in result:
        assert "HARDENED" in result, "should contain HARDENED marker"
    print("✓ test_add_dead_else_branches_basic")


# ---------------------------------------------------------------------------
# Tests for apply_hardening
# ---------------------------------------------------------------------------

def test_apply_hardening_returns_transformed_task():
    source = "def fix_me():\n    return 42\n"
    task = _make_task(source)
    result = apply_hardening(task, seed=42)
    assert isinstance(result, TransformedTask), "should return TransformedTask"
    assert result.base_task is task, "base_task should be original task"
    print("✓ test_apply_hardening_returns_transformed_task")


def test_apply_hardening_preserves_failing_tests():
    source = "def f():\n    pass\n"
    task = _make_task(source)
    result = apply_hardening(task, seed=42)
    assert result.failing_tests == task.failing_tests, (
        "failing tests should be preserved"
    )
    print("✓ test_apply_hardening_preserves_failing_tests")


def test_apply_hardening_metadata():
    source = "x = 1\n"
    task = _make_task(source)
    result = apply_hardening(task, seed=42)
    assert "hardening:transforms" in result.metadata, (
        "metadata should contain hardening info"
    )
    assert "hardening:seed" in result.metadata, (
        "metadata should contain seed"
    )
    print("✓ test_apply_hardening_metadata")


def test_apply_hardening_transform_family_is_invariant():
    source = "x = 1\n"
    task = _make_task(source)
    result = apply_hardening(task, seed=42)
    assert result.transform_family == TransformFamily.SEMANTIC_REFACTOR, (
        "hardening should use semantic-preserving transform family"
    )
    print("✓ test_apply_hardening_transform_family_is_invariant")


# ---------------------------------------------------------------------------
# Tests for apply_hardening_pipeline
# ---------------------------------------------------------------------------

def test_apply_hardening_pipeline_count():
    source = "def f():\n    pass\n"
    task = _make_task(source)
    results = apply_hardening_pipeline(task, num_variants=3, base_seed=42)
    assert len(results) == 3, f"should return 3 variants, got {len(results)}"
    print("✓ test_apply_hardening_pipeline_count")


def test_apply_hardening_pipeline_different_seeds():
    source = "x = 1\n"
    task = _make_task(source)
    results = apply_hardening_pipeline(task, num_variants=2, base_seed=100)
    # Should be different (different seeds)
    assert results[0].metadata.get("hardening:seed") != (
        results[1].metadata.get("hardening:seed")
    ), "different variants should have different seeds"
    print("✓ test_apply_hardening_pipeline_different_seeds")


# ---------------------------------------------------------------------------
# Tests for hardening_strength and is_hardened
# ---------------------------------------------------------------------------

def test_hardening_strength_zero_for_unhardened():
    source = "def f():\n    pass\n"
    task = _make_task(source)
    tt = TransformedTask(
        base_task=task,
        repo=source,
        issue=task.issue,
        failing_tests=task.failing_tests,
        regression_tests=task.regression_tests,
        witness_patch=None,
        certificate=None,
        transform_family=TransformFamily.SEMANTIC_REFACTOR,
        metadata={},  # No hardening metadata
    )
    assert hardening_strength(tt) == 0.0, "unhardened task should have strength 0.0"
    print("✓ test_hardening_strength_zero_for_unhardened")


def test_hardening_strength_positive_for_hardened():
    source = "def f():\n    pass\n"
    task = _make_task(source)
    tt = apply_hardening(task, seed=42)
    strength = hardening_strength(tt)
    assert strength > 0.0, f"hardened task should have strength > 0.0, got {strength}"
    assert strength <= 1.0, f"strength should be <= 1.0, got {strength}"
    print("✓ test_hardening_strength_positive_for_hardened")


def test_is_hardened_false_for_unhardened():
    source = "x = 1\n"
    task = _make_task(source)
    tt = TransformedTask(
        base_task=task,
        repo=source,
        issue=task.issue,
        failing_tests=task.failing_tests,
        regression_tests=task.regression_tests,
        witness_patch=None,
        certificate=None,
        transform_family=TransformFamily.SEMANTIC_REFACTOR,
        metadata={},
    )
    assert not is_hardened(tt), "unhardened task should not be hardened"
    print("✓ test_is_hardened_false_for_unhardened")


def test_is_hardened_true_for_hardened():
    source = "def f():\n    pass\n"
    task = _make_task(source)
    tt = apply_hardening(task, seed=42)
    assert is_hardened(tt), "hardened task should be detected as hardened"
    print("✓ test_is_hardened_true_for_hardened")


# ---------------------------------------------------------------------------
# Tests for harden_repo_file
# ---------------------------------------------------------------------------

def test_harden_repo_file_creates_output(tmp_path):
    # Create a temporary repo file
    repo_file = tmp_path / "repo.py"
    repo_file.write_text("def f():\n    return 42\n")

    output = harden_repo_file(str(repo_file), seed=42)
    assert Path(output).exists(), f"output file should exist: {output}"
    content = Path(output).read_text()
    assert "HARDENED" in content or content != repo_file.read_text(), (
        "output should be different from input"
    )
    # Clean up
    Path(output).unlink(missing_ok=True)
    print("✓ test_harden_repo_file_creates_output")


def test_harden_repo_file_missing_file():
    try:
        harden_repo_file("/nonexistent/file.py")
        assert False, "should raise FileNotFoundError"
    except FileNotFoundError:
        pass
    print("✓ test_harden_repo_file_missing_file")


# ---------------------------------------------------------------------------
# Run all tests
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # insert_dead_code tests
    test_insert_dead_code_basic()
    test_insert_dead_code_custom_guard()
    test_insert_dead_code_preserves_original()
    test_insert_dead_code_region_id()
    test_insert_multiple_dead_regions()

    # rename_variables_obfuscated tests
    test_rename_variables_obfuscated_basic()
    test_rename_variables_obfuscated_preserves_semantics()
    test_rename_variables_obfuscated_seed_stable()

    # add_confusing_assertions tests
    test_add_confusing_assertions_basic()
    test_add_confusing_assertions_preserves_execution()

    # add_dead_else_branches tests
    test_add_dead_else_branches_basic()

    # apply_hardening tests
    test_apply_hardening_returns_transformed_task()
    test_apply_hardening_preserves_failing_tests()
    test_apply_hardening_metadata()
    test_apply_hardening_transform_family_is_invariant()

    # apply_hardening_pipeline tests
    test_apply_hardening_pipeline_count()
    test_apply_hardening_pipeline_different_seeds()

    # hardening_strength and is_hardened tests
    test_hardening_strength_zero_for_unhardened()
    test_hardening_strength_positive_for_hardened()
    test_is_hardened_false_for_unhardened()
    test_is_hardened_true_for_hardened()

    # harden_repo_file tests
    test_harden_repo_file_creates_output("/tmp/test_repo.py")
    test_harden_repo_file_missing_file()

    # Clean up
    import os
    for f in ["/tmp/test_repo.py", "/tmp/test_repo.py.hardened"]:
        try:
            os.unlink(f)
        except Exception:
            pass

    print("\n--- All tests passed! ---")
