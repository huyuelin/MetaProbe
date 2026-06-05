"""AutoCodeRover agent adapter."""

from metaprobe.mr_spec import Task, TransformedTask
from .base import BaseAgent


class AutoCodeRoverAgent(BaseAgent):
    def __init__(self, llm_client=None):
        super().__init__("AutoCodeRover", llm_client)

    def solve(self, task):
        prompt = f"AutoCodeRover: fix in {getattr(task, 'repo_path', task.repo)}:\n{task.issue}"
        return self._call(prompt)

    def solve_transformed(self, tt):
        prompt = f"AutoCodeRover: fix in {tt.repo}:\n{tt.issue}"
        return self._call(prompt)

    def _call(self, prompt):
        if self.llm is None:
            return "--- a/placeholder\n+++ b/placeholder\n@@ -1 +1 @@\n- old\n+ new_autocoderover\n"
        try:
            resp, _ = self.llm.chat([{"role": "user", "content": prompt}])
            return resp["choices"][0]["message"]["content"]
        except Exception:
            return ""
