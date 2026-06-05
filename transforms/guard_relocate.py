"""Guard relocation transform (causal family)."""

from __future__ import annotations

import ast
import builtins
import os
import re
import shutil
import tempfile
import textwrap
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from metaprobe.generated_tests import generate_tests, write_generated_tests
from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


@dataclass
class GuardCandidate:
    rel_path: str
    new_lineno: int
    kind: str
    source: str
    names: Set[str] = field(default_factory=set)


@dataclass
class RelocationResult:
    repo_path: str
    success: bool
    metadata: Dict[str, object]
    generated_tests: List[str] = field(default_factory=list)


class GuardRelocator(BaseTransform):
    """MRSpec: guard relocation (causal family)."""

    def __init__(self, llm_client=None):
        super().__init__("guard_relocation", TransformFamily.GUARD_RELOCATION)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool((task.repo or task.repo_path) and task.witness_patch and self._extract_guards(task.witness_patch))

    def trans(self, task: Task) -> TransformedTask:
        result = self._relocate_guard(task)
        metadata = {
            "transform": "guard_relocation",
            "old_patch_should_fail": True,
            **result.metadata,
        }
        tt = TransformedTask(
            base_task=task,
            repo=result.repo_path,
            repo_path=result.repo_path,
            issue=task.issue,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, "witness_patch", ""),
            certificate=None,
            transform_family=self.family,
            metadata=metadata,
        )
        setattr(tt, "generated_tests", result.generated_tests)
        return tt

    def wit(self, task: Task) -> list:
        return [getattr(task, "witness_patch", "")]

    def _relocate_guard(self, task: Task) -> RelocationResult:
        candidates = self._extract_guards(task.witness_patch or "")
        metadata: Dict[str, object] = {"guard_candidates": len(candidates)}
        if not task.repo_path or not os.path.isdir(task.repo_path):
            return RelocationResult(
                repo_path=task.repo,
                success=False,
                metadata={**metadata, "relocation_status": "logical_only_no_checkout"},
            )

        dst = tempfile.mkdtemp(prefix="metaprobe_guard_")
        shutil.copytree(task.repo_path, dst, dirs_exist_ok=True)

        for candidate in candidates:
            ok, detail = self._try_relocate_candidate(dst, candidate)
            if not ok:
                continue
            generated_paths: List[str] = []
            tests = generate_tests(task, task.witness_patch or "", num_tests=3)
            if tests:
                generated_paths = write_generated_tests(dst, tests)
            
            # Verify old-patch-negative: witness patch should fail on transformed repo
            old_patch_fails = self._verify_old_patch_fails(dst, task, generated_paths)
            
            return RelocationResult(
                repo_path=dst,
                success=True,
                generated_tests=generated_paths,
                metadata={
                    **metadata,
                    "relocation_status": "applied",
                    "relocated_file": candidate.rel_path,
                    "relocated_guard_kind": candidate.kind,
                    **detail,
                    "generated_tests": generated_paths,
                    "old_patch_fails": old_patch_fails,
                },
            )

        return RelocationResult(
            repo_path=dst,
            success=False,
            metadata={**metadata, "relocation_status": "no_compatible_destination"},
        )

    def _try_relocate_candidate(self, repo_path: str, candidate: GuardCandidate) -> Tuple[bool, Dict[str, object]]:
        path = Path(repo_path) / candidate.rel_path
        if not path.exists():
            return False, {}
        source = path.read_text(encoding="utf-8", errors="ignore")
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return False, {}

        source_func = self._function_at_line(tree, candidate.new_lineno)
        if source_func is None:
            return False, {}
        functions = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        destinations = self._candidate_destinations(functions, source_func)

        for dest in destinations:
            mapped_guard = self._guard_for_destination(source, source_func, dest, candidate)
            if mapped_guard is None:
                continue
            new_source = self._insert_guard(source, dest, mapped_guard)
            try:
                ast.parse(new_source)
            except SyntaxError:
                continue
            path.write_text(new_source, encoding="utf-8")
            return True, {
                "source_function": source_func.name,
                "destination_function": dest.name,
                "destination_lineno": dest.lineno,
            }
        return False, {}

    def _candidate_destinations(self, functions: List[ast.AST], source_func: ast.AST) -> List[ast.AST]:
        callers = [fn for fn in functions if fn is not source_func and self._calls_function(fn, getattr(source_func, "name", ""))]
        others = [fn for fn in functions if fn is not source_func and fn not in callers]
        return callers + others

    def _guard_for_destination(self, module_source: str, source_func: ast.AST, dest: ast.AST,
                               candidate: GuardCandidate) -> Optional[str]:
        source_args = self._arg_names(source_func)
        if self._calls_function(dest, source_func.name):
            call = self._first_call(dest, source_func.name)
            mapping = self._call_argument_mapping(module_source, source_args, call)
            if candidate.names.issubset(mapping.keys()):
                return self._replace_names(candidate.source, mapping)
        dest_scope = self._scope_names(dest)
        if candidate.names.issubset(dest_scope):
            return candidate.source
        return None

    def _insert_guard(self, module_source: str, dest: ast.AST, guard_source: str) -> str:
        lines = module_source.splitlines(keepends=True)
        insert_idx = self._insertion_line(dest) - 1
        body_indent = self._line_indent(lines[insert_idx]) if 0 <= insert_idx < len(lines) else self._line_indent(lines[dest.lineno - 1]) + 4
        guard_block = self._normalize_guard_block(guard_source, body_indent)
        return "".join(lines[:insert_idx] + [guard_block] + lines[insert_idx:])

    def _insertion_line(self, func: ast.AST) -> int:
        body = getattr(func, "body", [])
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) and isinstance(body[0].value.value, str):
            return getattr(body[1], "lineno", body[0].end_lineno + 1) if len(body) > 1 else body[0].end_lineno + 1
        if body:
            return body[0].lineno
        return func.lineno + 1

    def _normalize_guard_block(self, guard_source: str, indent: int) -> str:
        dedented = textwrap.dedent(guard_source).strip("\n")
        stripped = dedented.strip()
        if stripped.startswith("if ") and stripped.endswith(":"):
            dedented += "\n    raise ValueError('metaprobe relocated guard')"
        elif stripped == "try:":
            dedented += "\n    pass\nexcept Exception:\n    raise"
        lines = dedented.splitlines()
        return "\n".join(" " * indent + line if line.strip() else "" for line in lines) + "\n"

    def _extract_guards(self, patch: str) -> List[GuardCandidate]:
        candidates: List[GuardCandidate] = []
        current_file: Optional[str] = None
        new_lineno = 0
        lines = patch.splitlines()
        i = 0
        while i < len(lines):
            raw = lines[i]
            if raw.startswith("+++ "):
                current_file = raw[4:].strip()
                if current_file.startswith("b/"):
                    current_file = current_file[2:]
                if current_file == "/dev/null":
                    current_file = None
                i += 1
                continue
            match = re.match(r"@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", raw)
            if match:
                new_lineno = int(match.group(1))
                i += 1
                continue
            if current_file is None or not current_file.endswith(".py") or not raw:
                i += 1
                continue
            prefix = raw[0]
            text = raw[1:] if prefix in " +-" else raw
            if prefix == "+" and not raw.startswith("+++"):
                stripped = text.strip()
                if self._is_guard_line(stripped):
                    block = self._collect_added_block(lines, i, text)
                    candidate = GuardCandidate(
                        rel_path=current_file,
                        new_lineno=new_lineno,
                        kind=self._guard_kind(stripped),
                        source=block,
                        names=self._load_names(block),
                    )
                    candidates.append(candidate)
                new_lineno += 1
            elif prefix != "-":
                new_lineno += 1
            i += 1
        return candidates

    def _collect_added_block(self, lines: List[str], start: int, first_text: str) -> str:
        base_indent = self._line_indent(first_text)
        block = [first_text]
        j = start + 1
        while j < len(lines):
            raw = lines[j]
            if not raw.startswith("+") or raw.startswith("+++"):
                break
            text = raw[1:]
            if text.strip() and self._line_indent(text) <= base_indent:
                break
            block.append(text)
            j += 1
        return "\n".join(line.rstrip() for line in block)

    def _load_names(self, guard_source: str) -> Set[str]:
        parse_source = textwrap.dedent(guard_source).strip("\n")
        if parse_source.strip().startswith("if ") and parse_source.strip().endswith(":"):
            parse_source += "\n    pass"
        if parse_source.strip() == "try:":
            parse_source += "\n    pass\nexcept Exception:\n    pass"
        try:
            tree = ast.parse(parse_source)
        except SyntaxError:
            return set(re.findall(r"\b[a-zA-Z_]\w*\b", parse_source)) - {"if", "assert", "try", "except", "raise", "return", "and", "or", "not", "is", "in", "None", "True", "False"}
        builtin_names = set(dir(builtins))
        return {
            node.id for node in ast.walk(tree)
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id not in builtin_names
        }

    def _function_at_line(self, tree: ast.AST, lineno: int) -> Optional[ast.AST]:
        best = None
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                end = getattr(node, "end_lineno", node.lineno)
                if node.lineno <= lineno <= end:
                    if best is None or node.lineno >= best.lineno:
                        best = node
        if best is not None:
            return best
        funcs = [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
        funcs.sort(key=lambda n: abs(n.lineno - lineno))
        return funcs[0] if funcs else None

    def _calls_function(self, fn: ast.AST, name: str) -> bool:
        return self._first_call(fn, name) is not None

    def _first_call(self, fn: ast.AST, name: str) -> Optional[ast.Call]:
        for node in ast.walk(fn):
            if isinstance(node, ast.Call):
                func = node.func
                if isinstance(func, ast.Name) and func.id == name:
                    return node
                if isinstance(func, ast.Attribute) and func.attr == name:
                    return node
        return None

    def _call_argument_mapping(self, module_source: str, source_args: List[str], call: Optional[ast.Call]) -> Dict[str, str]:
        if call is None:
            return {}
        mapping: Dict[str, str] = {}
        for name, arg in zip(source_args, call.args):
            mapping[name] = ast.get_source_segment(module_source, arg) or ast.unparse(arg)
        for kw in call.keywords:
            if kw.arg in source_args:
                mapping[kw.arg] = ast.get_source_segment(module_source, kw.value) or ast.unparse(kw.value)
        return mapping

    def _replace_names(self, source: str, mapping: Dict[str, str]) -> str:
        result = source
        for name, replacement in sorted(mapping.items(), key=lambda item: len(item[0]), reverse=True):
            result = re.sub(rf"\b{re.escape(name)}\b", replacement, result)
        return result

    def _arg_names(self, fn: ast.AST) -> List[str]:
        args = getattr(fn, "args", None)
        if args is None:
            return []
        return [a.arg for a in list(args.posonlyargs) + list(args.args)]

    def _scope_names(self, fn: ast.AST) -> Set[str]:
        names = set(self._arg_names(fn))
        for node in ast.walk(fn):
            if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Param)):
                names.add(node.id)
        return names

    def _is_guard_line(self, stripped: str) -> bool:
        return stripped.startswith("if ") or stripped.startswith("assert ") or stripped.startswith("try:") or stripped.startswith("except ")

    def _guard_kind(self, stripped: str) -> str:
        if stripped.startswith("if "):
            return "if"
        if stripped.startswith("assert "):
            return "assert"
        if stripped.startswith("try:") or stripped.startswith("except "):
            return "try_except"
        return "unknown"

    def _line_indent(self, line: str) -> int:
        return len(line) - len(line.lstrip(" "))

    def _verify_old_patch_fails(self, repo_path: str, task, generated_test_paths: List[str]) -> bool:
        """Verify that the witness patch fails on the transformed repo.
        
        Old-patch-negative evidence: the original witness patch should fail
        when applied to the transformed repo and run against T'_f ∪ T'_gen.
        
        Returns:
            True if old-patch-negative holds (witness patch fails)
            False otherwise
        """
        import subprocess
        witness_patch = task.witness_patch or ""
        if not witness_patch:
            return False
        
        # Write patch to temp file
        import tempfile
        import os
        patch_file_obj = tempfile.NamedTemporaryFile(mode='w', suffix='.patch', dir=repo_path, delete=False)
        patch_file = patch_file_obj.name
        try:
            patch_file_obj.write(witness_patch)
            patch_file_obj.close()
            
            # Try to apply patch
            apply_result = subprocess.run(
                ["git", "apply", "--check", patch_file],
                cwd=repo_path, capture_output=True, timeout=30
            )
            
            if apply_result.returncode != 0:
                # Patch doesn't apply - old-patch-negative holds
                return True
            
            # Patch applies - now run tests
            # Reset repo first
            subprocess.run(["git", "reset", "--hard", "HEAD"], cwd=repo_path, capture_output=True)
            
            # Apply patch for real
            apply_result2 = subprocess.run(
                ["git", "apply", patch_file],
                cwd=repo_path, capture_output=True, timeout=30
            )
            
            if apply_result2.returncode != 0:
                return True  # Apply failed unexpectedly
            
            # Run tests: failing_tests + generated_tests
            test_files = task.failing_tests or []
            test_files.extend(generated_test_paths or [])
            
            if not test_files:
                # No tests to run - consider it a pass (patch applies but no test to verify failure)
                return False
            
            test_result = subprocess.run(
                ["python", "-m", "pytest", "-x"] + test_files,
                cwd=repo_path, capture_output=True, timeout=120
            )
            
            # Reset repo
            subprocess.run(["git", "reset", "--hard", "HEAD"], cwd=repo_path, capture_output=True)
            
            # Old-patch-negative holds if tests FAIL (returncode != 0)
            return test_result.returncode != 0
            
        except Exception as e:
            # Log error and return False (conservative)
            print(f"[WARN] _verify_old_patch_fails error: {e}")
            return False
        finally:
            # Cleanup patch file
            try:
                import os
                os.unlink(patch_file)
            except Exception:
                pass
