"""Aider adapter."""

from metaprobe.mr_spec import Task, TransformedTask
from .base import BaseAgent


class AiderAgent(BaseAgent):
    """Aider adapter."""

    def __init__(self, llm_client=None):
        super().__init__("Aider", llm_client)

    def solve(self, task: Task) -> str:
        prompt = f"Aider: fix this issue in {task.repo_path}:\n\n{task.issue}"
        return self._call_llm(prompt)

    def solve_transformed(self, tt: TransformedTask) -> str:
        prompt = f"Aider: fix this issue in {tt.repo}:\n\n{tt.issue}"
        return self._call_llm(prompt)

    def _call_llm(self, prompt: str) -> str:
        if self.llm is None:
            return "--- a/placeholder\n+++ b/placeholder\n@@ -1,1 +1,1 @@\n- old\n+ new_aider\n"
        try:
            resp, _ = self.llm.chat([{"role": "user", "content": prompt}])
            return resp["choices"][0]["message"]["content"]
        except Exception:
            return ""
