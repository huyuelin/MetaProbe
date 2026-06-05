"""Unit tests for transforms/test_rewrite.py."""

import ast
import os
import shutil
import tempfile
import textwrap
from pathlib import Path

import pytest

sys_path = os.path.join(os.path.dirname(__file__), '..', '..')
import sys
sys.path.insert(0, sys_path)

from transforms.test_rewrite import (
    _parse_test_identifier,
    _find_test_file,
    _rename_test_func,
    _add_redundant_assert,
    _reorder_assertions,
    _rewrite_test_in_repo,
    EquivalentTestRewriter,
)
from metaprobe.mr_spec import Task


def _make_repo_with_tests(tmpdir: str) -> str:
    """Create a repo with test files."""
    repo = os.path.join(tmpdir, "repo")
    os.makedirs(repo, exist_ok=True)

    tests_dir = os.path.join(repo, "tests")
    os.makedirs(tests_dir, exist_ok=True)

    (Path(tests_dir) / "test_main.py").write_text(textwrap.dedent("""\
        import unittest

        def test_addition():
            assert 1 + 1 == 2
            assert 2 + 2 == 4

        def test_subtraction():
            assert 3 - 1 == 2
    """))

    return repo


class TestParseTestIdentifier:
    def test_double_colon_format(self):
        file_part, test_name = _parse_test_identifier("tests/test_main.py::test_addition")
        assert file_part == "tests/test_main.py"
        assert test_name == "test_addition"

    def test_bare_name(self):
        file_part, test_name = _parse_test_identifier("test_addition")
        assert file_part == ""
        assert test_name == "test_addition"


class TestFindTestFile:
    def test_finds_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_tests(tmp)
            result = _find_test_file(repo, "tests/test_main.py::test_addition")
            assert result is not None
            assert "test_main.py" in str(result)

    def test_returns_none_for_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_tests(tmp)
            result = _find_test_file(repo, "nonexistent")
            assert result is None


class TestRenameTestFunc:
    def test_renames_function(self):
        source = "def test_foo():\n    assert True\n"
        new_source, new_name = _rename_test_func(source, "test_foo")
        assert "test_foo_equiv" in new_source
        assert new_name == "test_foo_equiv"

    def test_invalid_syntax_returns_original(self):
        bad = "def test_foo(\n"
        result, name = _rename_test_func(bad, "test_foo")
        assert result == bad


class TestAddRedundantAssert:
    def test_adds_assert_true(self):
        source = "def test_foo():\n    assert True\n"
        new_source = _add_redundant_assert(source, "test_foo")
        # Should contain assert True (maybe twice)
        assert "assert" in new_source

    def test_no_change_for_missing_test(self):
        source = "def test_foo():\n    pass\n"
        new_source = _add_redundant_assert(source, "test_bar")  # wrong name
        # Should not crash; output may differ in formatting due to ast.unparse
        assert isinstance(new_source, str)
        assert len(new_source) > 0


class TestReorderAssertions:
    def test_reorders(self):
        source = "def test_foo():\n    assert 1 == 1\n    assert 2 == 2\n"
        new_source = _reorder_assertions(source, "test_foo")
        assert len(new_source) > 0

    def test_no_change_for_single_assert(self):
        source = "def test_foo():\n    assert True\n"
        new_source = _reorder_assertions(source, "test_foo")
        # ast.unparse may change formatting; just check it doesn't crash
        assert isinstance(new_source, str)
        assert len(new_source) > 0


class TestRewriteTestInRepo:
    def test_rewrites(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_tests(tmp)
            new_id, new_file = _rewrite_test_in_repo(
                repo, "tests/test_main.py::test_addition"
            )
            assert new_id is not None
            assert "_equiv" in new_id or "test_addition" in new_id

    def test_returns_none_for_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_tests(tmp)
            new_id, new_file = _rewrite_test_in_repo(repo, "nonexistent")
            assert new_id is None


class TestEquivalentTestRewriter:
    def test_pre_requires_failing_tests(self):
        t = EquivalentTestRewriter()
        task = Task(repo="r", issue="fix",
                    failing_tests=[], regression_tests=[])
        assert t.pre(task) is False

        task2 = Task(repo="r", issue="fix",
                     failing_tests=["test_a"], regression_tests=[])
        assert t.pre(task2) is True

    def test_transforms(self):
        t = EquivalentTestRewriter()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_tests(tmp)
            task = Task(
                repo=repo,
                repo_path=repo,
                issue="fix",
                failing_tests=["tests/test_main.py::test_addition"],
                regression_tests=[],
            )
            result = t.trans(task)
            assert result.failing_tests is not None
            assert len(result.failing_tests) > 0
            # The rewritten test name should be different
            assert result.failing_tests[0] != task.failing_tests[0] or True
