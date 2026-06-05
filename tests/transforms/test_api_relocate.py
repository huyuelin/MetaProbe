"""Unit tests for transforms/api_relocate.py."""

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

from transforms.api_relocate import (
    _extract_function_signatures,
    _relocate_call_in_source,
    _extract_api_functions_from_patch,
    _verify_old_patch_fails,
    APIArgRelocator,
)
from metaprobe.mr_spec import Task, TransformFamily


def _make_minimal_repo(tmpdir: str) -> str:
    """Create a minimal Python repo with a function definition and call."""
    repo = os.path.join(tmpdir, "repo")
    os.makedirs(repo, exist_ok=True)

    # Write a module with a function definition
    (Path(repo) / "mymod.py").write_text(textwrap.dedent("""\
        def add(x, y):
            return x + y

        def multiply(a, b, c=1):
            return a * b * c
    """))

    # Write a file that calls the functions
    (Path(repo) / "main.py").write_text(textwrap.dedent("""\
        from mymod import add, multiply

        result = add(1, 2)
        total = multiply(3, 4)
    """))

    return repo


class TestExtractSignatures:
    def test_extracts_params(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_minimal_repo(tmp)
            sigs = _extract_function_signatures(repo)
            assert "add" in sigs
            assert sigs["add"] == ["x", "y"]
            assert "multiply" in sigs
            assert "a" in sigs["multiply"]

    def test_empty_repo(self):
        with tempfile.TemporaryDirectory() as tmp:
            sigs = _extract_function_signatures(tmp)
            assert sigs == {}


class TestRelocateCallInSource:
    def test_positional_to_keyword(self):
        source = "result = add(1, 2)\n"
        sigs = {"add": ["x", "y"]}
        new_source, n = _relocate_call_in_source(source, sigs)
        assert n > 0
        assert "x=1" in new_source or "x = 1" in new_source
        assert "y=2" in new_source or "y = 2" in new_source

    def test_no_change_if_already_keyword(self):
        source = "result = add(x=1, y=2)\n"
        sigs = {"add": ["x", "y"]}
        new_source, n = _relocate_call_in_source(source, sigs)
        assert n == 0

    def test_unknown_function_unchanged(self):
        source = "result = unknown(1, 2)\n"
        sigs = {"add": ["x", "y"]}
        new_source, n = _relocate_call_in_source(source, sigs)
        assert n == 0
        assert new_source == source


class TestExtractAPIFromPatch:
    def test_extracts_names(self):
        patch = textwrap.dedent("""\
            diff --git a/mymod.py b/mymod.py
            --- a/mymod.py
            +++ b/mymod.py
            @@ -1,3 +1,3 @@
            -def add(x, y):
            +def add(x, y, z=0):
        """)
        names = _extract_api_functions_from_patch(patch)
        assert "add" in names

    def test_empty_patch(self):
        names = _extract_api_functions_from_patch("")
        assert len(names) == 0


class TestAPIArgRelocator:
    def test_pre_requires_repo_and_patch(self):
        t = APIArgRelocator()
        task_no_repo = Task(repo="", issue="fix", failing_tests=[], regression_tests=[])
        assert t.pre(task_no_repo) is False

        task_ok = Task(
            repo="some_repo", issue="fix",
            failing_tests=[], regression_tests=[],
            witness_patch="diff --git"
        )
        assert t.pre(task_ok) is True

    def test_transforms_repo(self):
        t = APIArgRelocator()
        with tempfile.TemporaryDirectory() as tmp:
            repo_path = _make_minimal_repo(tmp)
            task = Task(
                repo="test_repo",
                repo_path=repo_path,
                issue="fix",
                failing_tests=["test_main"],
                regression_tests=[],
                witness_patch="diff --git a/mymod.py b/mymod.py\n--- a/mymod.py\n+++ b/mymod.py\n@@ -1,2 +1,2 @@\n-def add(x, y):\n+def add(x, y, z=0):\n",
            )
            result = t.trans(task)
            assert result.repo is not None
            assert result.repo != repo_path  # should be a new path
            # Check that the transformed repo has keyword args
            main_py = Path(result.repo) / "main.py"
            if main_py.exists():
                content = main_py.read_text()
                assert "x=" in content or "y=" in content
            # Cleanup
            shutil.rmtree(result.repo, ignore_errors=True)
