"""Base class for all coding agents."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from metaprobe.mr_spec import Task, TransformedTask


class BaseAgent(ABC):
    """Base class for repository-level coding agents."""

    def __init__(self, name: str, llm_client=None):
        self.name = name
        self.llm = llm_client

    @abstractmethod
    def solve(self, task: Task) -> str:
        """Solve the base task and return a patch string."""
        pass

    @abstractmethod
    def solve_transformed(self, tt: TransformedTask) -> str:
        """Solve the transformed task and return a patch string."""
        pass

    def evaluate(self, task: Task, agent_patch: str) -> Dict[str, Any]:
        """Evaluate agent patch on a task."""
        from metaprobe.metrics import pass_predicate, sem_ok
        cer = getattr(task, 'cer_region', [])
        passed = pass_predicate(task, agent_patch)
        sem = sem_ok(task, agent_patch, cer)
        return {
            "agent": self.name,
            "task_id": getattr(task, 'task_id', 'unknown'),
            "patch": agent_patch[:500],
            "pass": passed,
            "sem_ok": sem,
        }
