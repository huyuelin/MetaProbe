"""Unit tests for transforms/distractor.py."""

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

from transforms.distractor import (
    _parse_patch_modified_lines,
    _find_uncovered_functions,
    _insert_distractor_in_file,
    _verify_disjointness,
    _verify_unreachability,
    DistractorInserter,
    DISTRACTOR_BEGIN,
    DISTRACTOR_END,
)
from metaprobe.mr_spec import Task


def _make_repo_with_uncovered(tmpdir: str) -> str:
    """Create a repo with an uncovered function."""
    repo = os.path.join(tmpdir, "repo")
    os.makedirs(repo, exist_ok=True)

    (Path(repo) / "utils.py").write_text(textwrap.dedent("""\
        def helper(x):
            return x * 2

        def unused_helper(y):
            # This function is never called
            return y + 100
    """))

    (Path(repo) / "main.py").write_text(textwrap.dedent("""\
        from utils import helper

        def main():
            return helper(5)
    """))

    return repo


class TestParsePatchModifiedLines:
    def test_extracts_modified_lines(self):
        patch = textwrap.dedent("""\
            diff --git a/utils.py b/utils.py
            --- a/utils.py
            +++ b/utils.py
            @@ -1,3 +1,3 @@
             def helper(x):
            -    return x * 2
            +    return x * 3
        """)
        result = _parse_patch_modified_lines(patch)
        assert "utils.py" in result
        assert len(result["utils.py"]) > 0

    def test_empty_patch(self):
        result = _parse_patch_modified_lines("")
        assert result == {}


class TestFindUncoveredFunctions:
    def test_finds_uncovered(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_uncovered(tmp)
            uncovered = _find_uncovered_functions(repo, covered_files=None)
            names = [u[1] for u in uncovered]
            assert "unused_helper" in names

    def test_excludes_covered(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_uncovered(tmp)
            # Mark helper as covered
            covered = {"utils.py": {1, 2, 3}}
            uncovered = _find_uncovered_functions(repo, covered_files=covered)
            names = [u[1] for u in uncovered]
            assert "helper" not in names


class TestInsertDistractorInFile:
    def test_inserts_distractor(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_uncovered(tmp)
            target = Path(repo) / "utils.py"
            success = _insert_distractor_in_file(target, "unused_helper", 4, 6)
            assert success is True
            content = target.read_text()
            assert DISTRACTOR_BEGIN in content
            assert "if False" in content

    def test_returns_false_for_nonexistent_func(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_uncovered(tmp)
            target = Path(repo) / "utils.py"
            success = _insert_distractor_in_file(target, "nonexistent", 1, 2)
            assert success is False


class TestVerifyDisjointness:
    def test_disjoint(self):
        patch_lines = {"utils.py": {2, 3}}
        result = _verify_disjointness("utils.py", 10, 20, patch_lines)
        assert result is True

    def test_not_disjoint(self):
        patch_lines = {"utils.py": {5, 6, 15}}
        result = _verify_disjointness("utils.py", 10, 20, patch_lines)
        assert result is False

    def test_different_file(self):
        patch_lines = {"other.py": {1, 2, 3}}
        result = _verify_disjointness("utils.py", 1, 10, patch_lines)
        assert result is True


class TestVerifyUnreachability:
    def test_if_false_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "test.py"
            f.write_text(
                "def f():\n"
                "    # DISTRACTOR_BEGIN\n"
                "    if False:\n"
                "        pass\n"
                "    # DISTRACTOR_END\n"
            )
            result = _verify_unreachability(f, 1)
            assert result is True

    def test_no_guard_returns_false(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "test.py"
            f.write_text("def f():\n    x = 1\n")
            result = _verify_unreachability(f, 1)
            assert result is False


class TestDistractorInserter:
    def test_pre_requires_repo(self):
        t = DistractorInserter()
        task = Task(repo="", issue="fix",
                    failing_tests=[], regression_tests=[])
        assert t.pre(task) is False

        task2 = Task(repo="some_repo", issue="fix",
                     failing_tests=[], regression_tests=[])
        assert t.pre(task2) is True

    def test_transforms(self):
        t = DistractorInserter()
        with tempfile.TemporaryDirectory() as tmp:
            repo = _make_repo_with_uncovered(tmp)
            task = Task(
                repo=repo,
                repo_path=repo,
                issue="fix",
                failing_tests=["test_main"],
                regression_tests=[],
                witness_patch="",
            )
            result = t.trans(task)
            assert result.metadata is not None
            assert "distractor_region" in result.metadata
            assert "unreachable" in result.metadata
            assert "disjoint" in result.metadata
