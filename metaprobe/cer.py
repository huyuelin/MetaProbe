"""
CER: Certificate-Supported Evidence Region.

Computes the evidence-weighted region that supports a repair task.
Uses learned combiner (logistic regression) over multiple evidence features.
"""

import json
import os
import subprocess
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

try:
    import numpy as np
    HAVE_NUMPY = True
except ImportError:
    HAVE_NUMPY = False

try:
    from sklearn.linear_model import LogisticRegression
    HAVE_SKLEARN = True
except ImportError:
    HAVE_SKLEARN = False


@dataclass
class CERConfig:
    tau: float = 0.5
    k: int = 5
    theta: float = 0.3
    granularity: str = "line"
    alpha_reg: float = 0.01
    random_seed: int = 42


@dataclass
class EvidenceVector:
    witness_edit_overlap: float = 0.0
    witness_same_function: float = 0.0
    witness_ast_distance: float = 0.0
    failing_coverage_line: float = 0.0
    failing_coverage_function: float = 0.0
    fail_pass_coverage_contrast: float = 0.0
    slice_depth: float = 0.0
    slice_data_dep: float = 0.0
    slice_ctrl_dep: float = 0.0
    stack_membership: float = 0.0
    assertion_var_proximity: float = 0.0
    log_token_match: float = 0.0
    old_patch_fail: float = 0.0
    witness_pass_gen: float = 0.0
    mutation_kill: float = 0.0
    human_l5_support: float = 0.0
    human_disagreement: float = 0.0

    def to_list(self) -> List[float]:
        return [
            self.witness_edit_overlap,
            self.witness_same_function,
            self.witness_ast_distance,
            self.failing_coverage_line,
            self.failing_coverage_function,
            self.fail_pass_coverage_contrast,
            self.slice_depth,
            self.slice_data_dep,
            self.slice_ctrl_dep,
            self.stack_membership,
            self.assertion_var_proximity,
            self.log_token_match,
            self.old_patch_fail,
            self.witness_pass_gen,
            self.mutation_kill,
            self.human_l5_support,
            self.human_disagreement,
        ]


class CERComputer:
    """Computes Certificate-Supported Evidence Region for a repair task."""

    FEATURE_NAMES = [
        "witness_edit_overlap", "witness_same_function", "witness_ast_distance",
        "failing_coverage_line", "failing_coverage_function", "fail_pass_coverage_contrast",
        "slice_depth", "slice_data_dep", "slice_ctrl_dep",
        "stack_membership", "assertion_var_proximity", "log_token_match",
        "old_patch_fail", "witness_pass_gen", "mutation_kill",
        "human_l5_support", "human_disagreement",
    ]

    def __init__(self, config: Optional[CERConfig] = None):
        self.config = config or CERConfig()
        self.alpha = None
        self.fitted = False
        self.frozen = False
        self.frozen_params = None  # Store frozen (tau, k, theta, granularity, alpha)

    def compute_evidence(self, region: Dict[str, Any], task) -> EvidenceVector:
        """Compute evidence vector z(r) for candidate region r."""
        ev = EvidenceVector()
        ev.witness_edit_overlap = self._calc_witness_edit_overlap(region, task)
        ev.witness_same_function = self._calc_witness_same_function(region, task)
        ev.witness_ast_distance = self._calc_witness_ast_distance(region, task)
        ev.failing_coverage_line = self._calc_failing_coverage(region, task, "line")
        ev.failing_coverage_function = self._calc_failing_coverage(region, task, "function")
        ev.fail_pass_coverage_contrast = self._calc_fail_pass_coverage_contrast(region, task)
        ev.slice_depth = self._calc_slice_depth(region, task)
        ev.slice_data_dep = self._calc_slice_data_dep(region, task)
        ev.slice_ctrl_dep = self._calc_slice_ctrl_dep(region, task)
        ev.stack_membership = self._calc_stack_membership(region, task)
        ev.assertion_var_proximity = self._calc_assertion_var_proximity(region, task)
        ev.log_token_match = self._calc_log_token_match(region, task)
        ev.old_patch_fail = self._calc_old_patch_fail(region, task)
        ev.witness_pass_gen = self._calc_witness_pass_gen(region, task)
        ev.mutation_kill = self._calc_mutation_kill(region, task)
        ev.human_l5_support = self._calc_human_l5_support(region, task)
        ev.human_disagreement = self._calc_human_disagreement(region, task)
        return ev

    def score_region(self, region: Dict[str, Any], task) -> float:
        """Score(r) = sigma(alpha^T z(r))."""
        ev = self.compute_evidence(region, task)
        z = np.array(ev.to_list(), dtype=float)
        if self.fitted and HAVE_NUMPY:
            alpha = np.array(self.alpha, dtype=float)
            logit = np.dot(alpha, z)
            return 1.0 / (1.0 + np.exp(-logit))
        return float(np.mean(z))

    def compute_cer(self, task, candidate_regions: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Compute CER_tau,k(x) = TopK_r(Score(r)) intersect {r: Score(r) >= tau}."""
        scores = []
        for r in candidate_regions:
            s = self.score_region(r, task)
            scores.append((s, r))
        scores.sort(key=lambda x: x[0], reverse=True)
        top_k = scores[:self.config.k]
        cer = [r for s, r in top_k if s >= self.config.tau]
        return cer

    def _eval_precision_recall(
        self, val_data: List[Tuple[Any, List[Dict], List[int]]]
    ) -> Tuple[float, float]:
        """Evaluate precision and recall on validation data.

        Args:
            val_data: List of (task, candidate_regions, labels) where
                labels[i] is 0 or 1 indicating region relevance.

        Returns:
            (precision, recall) tuple.
        """
        tp = fp = fn = 0

        for task, candidate_regions, labels in val_data:
            cer = self.compute_cer(task, candidate_regions)
            cer_indices = set()
            for r in cer:
                try:
                    idx = candidate_regions.index(r)
                    cer_indices.add(idx)
                except ValueError:
                    continue

            for i, region in enumerate(candidate_regions):
                is_relevant = labels[i] == 1
                is_predicted = i in cer_indices

                if is_predicted and is_relevant:
                    tp += 1
                elif is_predicted and not is_relevant:
                    fp += 1
                elif not is_predicted and is_relevant:
                    fn += 1

        precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        return precision, recall

    def _select_thresholds(self, val_data: List[Tuple[Any, List[Dict], List[int]]]) -> None:
        """Select best thresholds on validation data.

        Tries different combinations of (tau, k, theta, granularity) and
        selects the combination with precision >= 0.90 and maximum recall.

        Updates self.config with the selected parameters.
        """
        best_recall = -1.0
        best_params = None

        tau_values = [0.1, 0.3, 0.5, 0.7, 0.9]
        k_values = [3, 5, 10, 20]
        theta_values = [0.1, 0.3, 0.5]
        granularity_values = ["line", "function"]

        for tau in tau_values:
            for k in k_values:
                for theta in theta_values:
                    for granularity in granularity_values:
                        old_tau = self.config.tau
                        old_k = self.config.k
                        old_theta = self.config.theta
                        old_gran = self.config.granularity

                        self.config.tau = tau
                        self.config.k = k
                        self.config.theta = theta
                        self.config.granularity = granularity

                        precision, recall = self._eval_precision_recall(val_data)

                        self.config.tau = old_tau
                        self.config.k = old_k
                        self.config.theta = old_theta
                        self.config.granularity = old_gran

                        if precision >= 0.90 and recall > best_recall:
                            best_recall = recall
                            best_params = (tau, k, theta, granularity)

        if best_params is not None:
            self.config.tau, self.config.k, self.config.theta, self.config.granularity = best_params

    def fit(self, dev_data: List[Tuple[EvidenceVector, int]], val_data: Optional[List[Tuple[Any, List[Dict], List[int]]]] = None):
        """Fit alpha using l2-regularized logistic regression on dev labels.

        If val_data is provided, also performs validation threshold selection
        to choose best (tau, k, theta, granularity) with precision >= 0.90.

        After fitting and threshold selection, parameters are frozen to prevent
        re-optimization during evaluation (Task 3.5: parameter freezing).
        """
        if self.frozen:
            raise RuntimeError(
                "Cannot fit: parameters are frozen. "
                "Create a new CERComputer instance for re-training."
            )

        if not HAVE_SKLEARN or not HAVE_NUMPY:
            self.alpha = [1.0 / len(self.FEATURE_NAMES)] * len(self.FEATURE_NAMES)
            self.fitted = True
        else:
            X = np.array([ev.to_list() for ev, _ in dev_data])
            y = np.array([label for _, label in dev_data])
            model = LogisticRegression(
                penalty="l2", C=1.0 / self.config.alpha_reg,
                random_state=self.config.random_seed, max_iter=1000
            )
            model.fit(X, y)
            self.alpha = model.coef_[0].tolist()
            self.fitted = True

        # Validation threshold selection (Task 3.4)
        if val_data is not None:
            self._select_thresholds(val_data)

        # Freeze parameters (Task 3.5)
        self.frozen = True
        self.frozen_params = {
            "tau": self.config.tau,
            "k": self.config.k,
            "theta": self.config.theta,
            "granularity": self.config.granularity,
            "alpha": self.alpha,
        }

    def _calc_witness_edit_overlap(self, region, task) -> float:
        witness_patch = getattr(task, 'witness_patch', '')
        region_lines = region.get('lines', [])
        if not witness_patch or not region_lines:
            return 0.0
        overlap = sum(1 for line in region_lines if line in witness_patch)
        return min(1.0, overlap / max(len(region_lines), 1))

    def _calc_witness_same_function(self, region, task) -> float:
        return float(region.get('same_function_as_witness', False))

    def _calc_failing_coverage(self, region, task, granularity: str) -> float:
        covered_lines = region.get('covered_by_failing', [])
        return min(1.0, len(covered_lines) / max(region.get('total_lines', 1), 1))

    def _calc_slice_depth(self, region, task) -> float:
        return float(region.get('slice_depth', 0)) / 10.0

    def _calc_old_patch_fail(self, region, task) -> float:
        return float(region.get('old_patch_fails_gen_tests', False))

    def _calc_witness_pass_gen(self, region, task) -> float:
        return float(region.get('witness_passes_gen_tests', False))

    def _calc_mutation_kill(self, region, task) -> float:
        killed = region.get('mutations_killed', 0)
        total = region.get('mutations_total', 1)
        return min(1.0, killed / max(total, 1))

    def _calc_witness_ast_distance(self, region, task) -> float:
        """Compute 1 - normalized AST edit distance between region and witness patch."""
        witness_patch = getattr(task, "witness_patch", "")
        region_lines = region.get("lines", [])
        if not witness_patch or not region_lines:
            return 0.0
        try:
            import ast
            region_source = "\n".join(region_lines)
            # extract added lines from witness patch
            patch_lines = [
                line[1:] for line in witness_patch.splitlines()
                if line.startswith("+") and not line.startswith("+++")
            ]
            patch_source = "\n".join(patch_lines)
            if not patch_source or not region_source:
                return 0.0
            tree_region = _dump_ast(region_source)
            tree_patch = _dump_ast(patch_source)
            max_len = max(len(tree_region), len(tree_patch), 1)
            dist = _edit_distance(tree_region, tree_patch)
            return 1.0 - min(1.0, dist / max_len)
        except Exception:
            return 0.0

    def _calc_fail_pass_coverage_contrast(self, region, task) -> float:
        """Compute contrast between failing-test coverage and passing-test coverage.

        Returns normalized contrast score in [0, 1].
        """
        failing_cov = region.get('covered_by_failing', [])
        passing_cov = region.get('covered_by_passing', [])
        if not failing_cov:
            return 0.0
        # Jaccard contrast: |failing - passing| / |failing ∪ passing|
        fail_set = set(failing_cov)
        pass_set = set(passing_cov)
        diff = len(fail_set - pass_set)
        union = len(fail_set | pass_set)
        return min(1.0, diff / max(union, 1))

    def _calc_slice_data_dep(self, region, task) -> float:
        """Compute data dependency slice depth/size for the region.

        Uses static analysis to approximate data dependency slice.
        Returns normalized score in [0, 1].
        """
        # Approximate: use region slice_depth as proxy for data dep slice
        # In full implementation, would compute actual data dependency slice
        return min(1.0, float(region.get('data_slice_size', region.get('slice_depth', 0))) / 20.0)

    def _calc_slice_ctrl_dep(self, region, task) -> float:
        """Compute control dependency slice depth/size for the region.

        Uses static analysis to approximate control dependency slice.
        Returns normalized score in [0, 1].
        """
        # Approximate: use region ctrl_slice_size if available
        return min(1.0, float(region.get('ctrl_slice_size', 0)) / 20.0)

    def _calc_stack_membership(self, region, task) -> float:
        """Check if region is in the call stack of failing tests.

        Returns 1.0 if region appears in call stack, 0.0 otherwise.
        """
        stack = region.get('call_stack', [])
        region_funcs = region.get('functions', [])
        if not stack or not region_funcs:
            return 0.0
        # Check overlap between region functions and call stack
        overlap = any(func in stack for func in region_funcs)
        return 1.0 if overlap else 0.0

    def _calc_assertion_var_proximity(self, region, task) -> float:
        """Compute proximity of variables in region to assertions.

        Returns score in [0, 1] based on variable overlap with assertions.
        """
        region_vars = set(region.get('variables', []))
        assertion_vars = set(region.get('assertion_variables', []))
        if not region_vars or not assertion_vars:
            return 0.0
        overlap = len(region_vars & assertion_vars)
        return min(1.0, overlap / max(len(region_vars), 1))

    def _calc_log_token_match(self, region, task) -> float:
        """Match log messages with region tokens.

        Returns fraction of log tokens that match region tokens.
        """
        region_tokens = set(region.get('tokens', []))
        log_tokens = set(region.get('log_tokens', []))
        if not region_tokens or not log_tokens:
            return 0.0
        matches = len(region_tokens & log_tokens)
        return min(1.0, matches / max(len(log_tokens), 1))

    def _calc_human_l5_support(self, region, task) -> float:
        """Load human evaluation support at L5.

        Returns support score from human annotators, or 0.0 if no data.
        """
        # Load from human annotation data if available
        human_data = region.get('human_l5', None)
        if human_data is None:
            return 0.0
        return float(human_data.get('support', 0.0))

    def _calc_human_disagreement(self, region, task) -> float:
        """Load human disagreement on labeling.

        Returns disagreement score (1 - agreement), or 0.0 if no data.
        """
        # Load from human annotation data if available
        human_data = region.get('human_disagreement', None)
        if human_data is None:
            return 0.0
        return float(human_data.get('disagreement', 0.0))


def split_repo_disjoint(
    records: List[Dict],
    random_seed: int = 42,
) -> Tuple[List[Dict], List[Dict], List[Dict]]:
    """Split records into dev/val/eval sets with repository-disjoint constraint.

    Implements the 30/20/50 repository-disjoint split described in the paper:
    - 30% of repositories for development (training)
    - 20% of repositories for validation (threshold selection)
    - 50% of repositories for evaluation (final testing)

    All samples from the same repository are guaranteed to be in the same split.

    Args:
        records: List of record dicts, each must have a 'repo' field.
        random_seed: Random seed for reproducible shuffling.

    Returns:
        Tuple of (dev_records, val_records, eval_records).
    """
    import random
    random.seed(random_seed)

    # Group records by repository
    repo_to_records: Dict[str, List[Dict]] = {}
    for r in records:
        repo = r.get("repo", "unknown")
        if repo not in repo_to_records:
            repo_to_records[repo] = []
        repo_to_records[repo].append(r)

    # Get unique repos and shuffle
    repos = list(repo_to_records.keys())
    random.shuffle(repos)

    # Split repos: 30% dev, 20% val, 50% eval
    n_repos = len(repos)
    n_dev = int(0.3 * n_repos)
    n_val = int(0.2 * n_repos)
    # n_eval = n_repos - n_dev - n_val (remaining)

    dev_repos = repos[:n_dev]
    val_repos = repos[n_dev : n_dev + n_val]
    eval_repos = repos[n_dev + n_val :]

    # Collect records for each split
    dev_records: List[Dict] = []
    val_records: List[Dict] = []
    eval_records: List[Dict] = []

    for repo in dev_repos:
        dev_records.extend(repo_to_records[repo])
    for repo in val_repos:
        val_records.extend(repo_to_records[repo])
    for repo in eval_repos:
        eval_records.extend(repo_to_records[repo])

    return dev_records, val_records, eval_records


def align_regions(er_a: List[Dict], er_b: List[Dict], theta: float = 0.3) -> bool:
    """Align_theta(E, C): region E overlaps evidence region C at granularity by >= theta."""
    if not er_a or not er_b:
        return False
    overlap = sum(1 for r in er_a if any(overlap_region(r, c) >= theta for c in er_b))
    return overlap > 0


def overlap_region(r1: Dict, r2: Dict, theta: float = 0.3) -> float:
    lines1 = set(r1.get('lines', []))
    lines2 = set(r2.get('lines', []))
    if not lines1 or not lines2:
        return 0.0
    return len(lines1 & lines2) / max(len(lines1 | lines2), 1)
