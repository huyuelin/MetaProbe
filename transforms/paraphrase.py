"""Issue-preserving paraphrase transform."""

from typing import Any, Dict, List
from metaprobe.mr_spec import Task, TransformedTask, TransformFamily
from .base import BaseTransform


class IssueParaphraser(BaseTransform):
    """MRSpec: issue-preserving paraphrase (invariant family)."""

    def __init__(self, llm_client=None):
        super().__init__("issue_paraphrase", TransformFamily.ISSUE_PARAPHRASE)
        self.llm = llm_client

    def pre(self, task: Task) -> bool:
        return bool(task.issue and len(task.issue) > 20)

    def trans(self, task: Task) -> TransformedTask:
        """Generate a paraphrase of the issue using LLM."""
        paraphrased_issue = self._paraphrase(task.issue)
        return TransformedTask(
            base_task=task,
            repo=task.repo,
            issue=paraphrased_issue,
            failing_tests=task.failing_tests,
            regression_tests=task.regression_tests,
            witness_patch=getattr(task, 'witness_patch', ''),
            certificate=None,
            transform_family=self.family,
            metadata={"transform": "paraphrase", "original_issue": task.issue[:200]},
        )

    def wit(self, task: Task) -> List[str]:
        return [getattr(task, 'witness_patch', '')]

    def _paraphrase(self, issue: str) -> str:
        if self.llm is None:
            return issue + " [PARAPHRASED]"
        prompt = (
            "Rewrite the following issue description preserving ALL technical details. "
            "Do NOT change code snippets, error messages, or version numbers.\n\n" + issue
        )
        try:
            resp, _ = self.llm.chat([{"role": "user", "content": prompt}])
            return resp["choices"][0]["message"]["content"]
        except Exception:
            return issue + " [PARAPHRASED-FALLBACK]"
