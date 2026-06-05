"""Base class for all transform generators."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from metaprobe.mr_spec import MRSpec, Task, TransformFamily


class BaseTransform(ABC):
    """Base class for metamorphic relation transforms."""

    def __init__(self, name: str, family: TransformFamily):
        self.name = name
        self.family = family

    @abstractmethod
    def pre(self, task: Task) -> bool:
        """Check preconditions for this transform on the task."""
        pass

    @abstractmethod
    def trans(self, task: Task) -> Any:
        """Apply the transformation to produce a TransformedTask."""
        pass

    @abstractmethod
    def wit(self, task: Task) -> List[str]:
        """Get witness patch(es) for the base task."""
        pass

    def to_mrspec(self) -> MRSpec:
        """Convert to MRSpec."""
        return MRSpec(
            name=self.name,
            family=self.family,
            pre=self.pre,
            trans=self.trans,
            wit=self.wit(),
            check=self._default_check,
            oracle=self._default_oracle,
        )

    def _default_check(self, tt: Any) -> bool:
        return True

    def _default_oracle(self, tt: Any, agent_patch: str) -> bool:
        return True
