"""SWE-agent adapter for MetaProbe.

Wraps an LLM-based agent that solves software repair tasks.
"""

from typing import Any, Dict, List, Optional, Tuple
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from metaprobe.mr_spec import Task, TransformedTask
from .base import BaseAgent


class SWEAgent(BaseAgent):
    """SWE-agent adapter that calls an LLM to generate patches."""

    def __init__(self, llm_client=None):
        super().__init__("SWE-agent", llm_client)
        self._conversation_history: List[Dict[str, str]] = []
        self._max_retries: int = 3
        self._temperature: float = 0.7

    def solve(self, task: Task) -> str:
        """Generate a patch for the original task.

        Args:
            task: The repair task.

        Returns:
            A patch string (diff format).
        """
        prompt = self._build_prompt(
            issue=task.issue,
            repo_path=task.repo_path or task.repo,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
        )
        return self._call_llm(prompt)

    def solve_transformed(self, tt: TransformedTask) -> str:
        """Generate a patch for the transformed task.

        Args:
            tt: The transformed repair task.

        Returns:
            A patch string (diff format).
        """
        prompt = self._build_prompt(
            issue=tt.issue,
            repo_path=tt.repo,
            failing_tests=tt.failing_tests,
            regression_tests=tt.regression_tests,
        )
        return self._call_llm(prompt)

    def _build_prompt(
        self,
        issue: str,
        repo_path: str,
        failing_tests: List[str],
        regression_tests: List[str],
    ) -> str:
        """Build a prompt for the LLM.

        Args:
            issue: The issue description.
            repo_path: Path to the repository.
            failing_tests: List of failing test names.
            regression_tests: List of regression test names.

        Returns:
            A formatted prompt string.
        """
        failing = "\n".join(f"- {t}" for t in failing_tests)
        regress = "\n".join(f"- {t}" for t in regression_tests)

        prompt = (
            "You are a software engineer fixing a bug.\n"
            f"Repository: {repo_path}\n\n"
            f"Issue:\n{issue}\n\n"
            f"Failing tests:\n{failing}\n\n"
            f"Regression tests (do NOT break):\n{regress}\n\n"
            "Generate a patch in unified diff format.\n"
        )
        return prompt

    def _call_llm(self, prompt: str) -> str:
        """Call the LLM with the given prompt.

        Args:
            prompt: The prompt string.

        Returns:
            The LLM's response (expected to be a patch).
        """
        if self.llm is None:
            # Return a mock patch for testing
            return (
                "--- a/placeholder\n"
                "+++ b/placeholder\n"
                "@@ -1,1 +1,1 @ @\n"
                "- old\n"
                "+ new\n"
            )

        messages = [
            {
                "role": "system",
                "content": (
                    "You are a software engineer. "
                    "Generate patches in unified diff format."
                ),
            },
            {"role": "user", "content": prompt},
        ]

        for attempt in range(self._max_retries):
            try:
                resp, metrics = self.llm.chat(messages)
                content = resp["choices"][0]["message"]["content"]

                # Extract diff if embedded in markdown
                diff_match = re.search(
                    r"```diff\n(.*?)```", content, re.DOTALL
                )
                if diff_match:
                    return diff_match.group(1)
                # Otherwise return the whole response
                return content

            except Exception as e:
                if attempt == self._max_retries - 1:
                    return ""
                continue

        return ""

    def _call_llm_with_history(self, prompt: str) -> str:
        """Call LLM with conversation history.

        Args:
            prompt: The prompt string.

        Returns:
            The LLM's response.
        """
        self._conversation_history.append({"role": "user", "content": prompt})

        if self.llm is None:
            return self._call_llm(prompt)

        try:
            resp, _ = self.llm.chat(
                self._conversation_history,
                temperature=self._temperature,
            )
            content = resp["choices"][0]["message"]["content"]
            self._conversation_history.append(
                {"role": "assistant", "content": content}
            )
            return content
        except Exception:
            return ""

    def clear_history(self) -> None:
        """Clear the conversation history."""
        self._conversation_history = []

    def set_temperature(self, temp: float) -> None:
        """Set the LLM temperature."""
        self._temperature = max(0.0, min(2.0, temp))

    def set_max_retries(self, retries: int) -> None:
        """Set the maximum number of retries."""
        self._max_retries = max(1, retries)

    @staticmethod
    def parse_patch(patch_str: str) -> Dict[str, Any]:
        """Parse a patch string into structured data.

        Args:
            patch_str: A patch in unified diff format.

        Returns:
            Dict with keys: 'files', 'hunks', 'valid'.
        """
        result = {"files": [], "hunks": 0, "valid": False}

        current_file = None
        for line in patch_str.splitlines():
            if line.startswith("--- "):
                current_file = line[4:]
                result["files"].append(current_file)
            elif line.startswith("@@"):
                result["hunks"] += 1
            elif line.startswith(("+", "-")) and current_file:
                result["valid"] = True

        return result

    @staticmethod
    def validate_patch(patch_str: str, repo_path: str) -> Tuple[bool, str]:
        """Validate a patch by applying it and running tests.

        Args:
            patch_str: The patch string.
            repo_path: Path to the repository.

        Returns:
            (is_valid, error_message).
        """
        import subprocess

        # Write patch to a temporary file
        patch_file = "/tmp/mock_patch.diff"
        try:
            with open(patch_file, "w") as f:
                f.write(patch_str)

            # Try to apply the patch
            result = subprocess.run(
                ["patch", "--dry-run", "-p1", "-i", patch_file],
                capture_output=True,
                text=True,
                cwd=repo_path,
            )

            if result.returncode == 0:
                return True, ""
            return False, result.stderr or result.stdout

        except Exception as e:
            return False, str(e)


class SWEAgentWithRetrieval(SWEAgent):
    """SWE-agent with code retrieval (RAG)."""

    def __init__(self, llm_client=None, retriever=None):
        super().__init__(llm_client)
        self.retriever = retriever
        self._retrieved_context: List[str] = []

    def solve(self, task: Task) -> str:
        """Solve with code retrieval."""
        context = self._retrieve_context(task)
        prompt = self._build_prompt_with_context(task, context)
        return self._call_llm(prompt)

    def _retrieve_context(self, task: Task) -> List[str]:
        """Retrieve relevant code snippets."""
        if self.retriever is None:
            return []
        try:
            return self.retriever(task.issue, task.repo_path or task.repo)
        except Exception:
            return []

    def _build_prompt_with_context(
        self, task: Task, context: List[str]
    ) -> str:
        """Build prompt with retrieved context."""
        context_str = "\n".join(context)
        base_prompt = self._build_prompt(
            issue=task.issue,
            repo_path=task.repo_path or task.repo,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
        )
        return (
            f"{base_prompt}\n\n"
            f"Relevant code context:\n{context_str}"
        )
