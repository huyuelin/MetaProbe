"""
MRSpec: Metamorphic Relation Specification.

Defines each relation as MR = (Pre, Trans, Wit, Check, Oracle).
- Pre: preconditions that must hold on the base task
- Trans: transformation function that produces the transformed task
- Wit: witness patch(es) for the base task
- Check: certificate checker obligations
- Oracle: oracle predicate for the transformed task
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional, Tuple


class TransformFamily(str, Enum):
    ISSUE_PARAPHRASE = "issue_paraphrase"
    SEMANTIC_REFACTOR = "semantic_refactoring"
    EQ_TEST_REWRITE = "equivalent_test_rewrite"
    DISTRACTOR_INSERT = "distractor_insertion"
    GUARD_RELOCATION = "guard_relocation"
    API_ARG_RELOCATION = "api_argument_relocation"


class CertificateLevel(str, Enum):
    L0_BUILD = "L0"
    L1_FAIL_PRESERVE = "L1"
    L2_WITNESS_PASS = "L2"
    L3_COVERAGE = "L3"
    L4_RELATION_OBLIGATION = "L4"
    L5_HUMAN_AUDIT = "L5"
    L6_LEAN_TRACE = "L6"


@dataclass
class MRSpec:
    """Metamorphic Relation Specification."""
    name: str
    family: TransformFamily
    pre: Callable[["Task"], bool]
    trans: Callable[["Task"], "TransformedTask"]
    wit: List[str]  # witness patch texts
    check: Callable[["TransformedTask"], "Certificate"]
    oracle: Callable[["TransformedTask", str], bool]

    def validate_precondition(self, task: "Task") -> bool:
        return self.pre(task)

    def apply(self, task: "Task") -> "TransformedTask":
        assert self.validate_precondition(task), f"Precondition failed for {self.name}"
        return self.trans(task)

    def check_certificate(self, tt: "TransformedTask") -> "Certificate":
        return self.check(tt)

    def evaluate_oracle(self, tt: "TransformedTask", agent_patch: str) -> bool:
        return self.oracle(tt, agent_patch)


@dataclass
class Task:
    """Base repository-level repair task: x = (R, I, T_f, T_r)."""
    repo: str
    issue: str
    failing_tests: List[str]
    regression_tests: List[str]
    repo_path: Optional[str] = None
    commit: Optional[str] = None
    task_id: Optional[str] = None
    witness_patch: Optional[str] = None


@dataclass
class TransformedTask:
    """Transformed repair task: x' = (R', I', T'_f, T'_r, W', C')."""
    base_task: Task
    repo: str
    issue: str
    failing_tests: List[str]
    regression_tests: List[str]
    witness_patch: str
    certificate: Optional["Certificate"] = None
    transform_family: Optional[TransformFamily] = None
    metadata: Dict[str, Any] = field(default_factory=dict)
    repo_path: Optional[str] = None


@dataclass
class Certificate:
    """Certificate with evidence package."""
    level: CertificateLevel
    task_id: str
    transform_family: TransformFamily
    checks: Dict[str, bool] = field(default_factory=dict)
    evidence: Dict[str, Any] = field(default_factory=dict)
    human_audit: Optional[Dict[str, Any]] = None
    lean_proof: Optional[str] = None

    def is_valid(self, min_level: CertificateLevel = CertificateLevel.L0_BUILD) -> bool:
        level_order = list(CertificateLevel)
        idx_self = level_order.index(self.level)
        idx_min = level_order.index(min_level)
        if idx_self < idx_min:
            return False
        return all(v for k, v in self.checks.items() if k.startswith("check_"))
