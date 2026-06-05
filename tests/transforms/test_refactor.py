"""Unit tests for transforms/refactor.py."""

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

from transforms.refactor import (
    _VarRenamer,
    _refactor_function,
    _refactor_source,
    _verify_refactored_code,
    SemanticRefactorer,
)
from metaprobe.mr_spec import Task


def _make_repo_with_functions(tmpdir: str) -> str:
    """Create a repo with functions to refactor."""
    repo = os.path.join(tmpdir, "repo")
    os.makedirs(repo, exist_ok=True)

    (Path(repo) / "utils.py").write_text(textwrap.dedent("""\
        def add(x, y):
            result = x + y
            return result

        def multiply(a, b):
            temp = a * b
            return temp
    """))

    (Path(repo) / "main.py").write_text(textwrap.dedent("""\
        from utils import add, multiply

        def main():
            r = add(1, 2)
            return r
    """))

    return repo


class TestVarRenamer:
    def test_renames_local_vars(self):
        source = "def f(x):\n    y = x + 1\n    return y\n"
        tree = ast.parse(source)
        func = tree.body[0]
        renamer = _VarRenamer(func)
        # Should rename 'y' (local) but not 'x' (param)
        assert "x" not in renamer.renames
        assert "y" in renamer.renames

    def test_does_not_rename_params(self):
        source = "def f(x, y):\n    return x + y\n"
        tree = ast.parse(source)
        func = tree.body[0]
        renamer = _VarRenamer(func)
        assert "x" not in renamer.renames
        assert "y" not in renamer.renames


class TestRefactorFunction:
    def test_returns_function_def(self):
        source = "def f(x):\n    y = 1\n    return y\n"
        tree = ast.parse(source)
        func = tree.body[0]
        result = _refactor_function(func)
        assert isinstance(result, ast.FunctionDef)

    def test_renames_in_ast(self):
        source = "def f(x):\n    y = 1\n    return y\n"
        tree = ast.parse(source)
        func = tree.body[0]
        result = _refactor_function(func)
        new_source = ast.unparse(result)
        # The local var 'y' should be renamed
        assert "y" not in new_source or "_f_v" in new_source


class TestRefactorSource:
    def test_returns_string(self):
        source = "def f(x):\n    y = 1\n    return y\n"
        new_source, n = _refactor_source(source)
        assert isinstance(new_source, str)
        assert len(new_source) > 0

    def test_refactored_code_parses(self):
        source = "def f(x):\n    y = 1\n    return y\n"
        new_source, _ = _refactor_source(source)
        # Should parse without error
        tree = ast.parse(new_source)
        assert tree is not None

    def test_invalid_syntax_returns_original(self):
        bad_source = "def f(x:\n"  # missing paren
        new_source, n = _refactor_source(bad_source)
        assert new_source == bad_source
        assert n == 0


class TestVerifyRefactoredCode:
    def test_valid_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_functions(tmp)
            result = _verify_refactored_code(repo)
            assert result is True

    def test_invalid_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = os.path.join(tmp, "repo")
            os.makedirs(repo)
            (Path(repo) / "bad.py").write_text("def f(x:\n")
            result = _verify_refactored_code(repo)
            assert result is False


class TestSemanticRefactorer:
    def test_pre_requires_repo(self):
        t = SemanticRefactorer()
        task = Task(repo="", issue="fix",
                    failing_tests=[], regression_tests=[])
        assert t.pre(task) is False

        task2 = Task(repo="some_repo", issue="fix",
                     failing_tests=[], regression_tests=[])
        assert t.pre(task2) is True

    def test_transforms_repo(self):
        t = SemanticRefactorer()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_functions(tmp)
            task = Task(
                repo=repo,
                repo_path=repo,
                issue="fix",
                failing_tests=["test_main"],
                regression_tests=[],
            )
            result = t.trans(task)
            assert result.repo is not None
            assert result.repo != repo  # should be a new path
            assert result.metadata is not None
            assert "tests_pass" in result.metadata
            # Cleanup
            shutil.rmtree(result.repo, ignore_errors=True)
