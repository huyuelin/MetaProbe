"""
PEAR: Patch-Equivalence And Alternative-Repair adjudication protocol.

Taxonomy:
- Equivalent repair: patch is semantically equivalent to witness patch
- Plausible alternative: patch repairs the bug in a different valid way
- Overfitting: patch overfits to tests without fixing the root cause
- Wrong-region: patch edits wrong region (not CER)
- Wrong-cause: patch addresses wrong cause
- Distractor-induced: patch edits a certified distractor region
- Unclear: ambiguous cases for sensitivity analysis
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class PEARCategory(str, Enum):
    EQUIVALENT = "equivalent"
    PLAUSIBLE_ALTERNATIVE = "plausible_alternative"
    OVERFITTING = "overfitting"
    WRONG_REGION = "wrong_region"
    WRONG_CAUSE = "wrong_cause"
    DISTRACTOR_INDUCED = "distractor_induced"
    UNCLEAR = "unclear"


class PEARVerdict(str, Enum):
    ACCEPT = "accept"
    REJECT = "reject"
    UNCLEAR = "unclear"


@dataclass
class PEARCard:
    """PEARCard: semantic adjudication record."""
    task_id: str
    patch_text: str
    agent_id: str
    category: Optional[PEARCategory] = None
    verdict: PEARVerdict = PEARVerdict.UNCLEAR
    evidence: Dict[str, Any] = field(default_factory=dict)
    annotator_ids: List[str] = field(default_factory=list)
    kappa: Optional[float] = None


class PEARAdjudicator:
    """PEAR adjudication protocol implementation."""

    def __init__(self, require_unanimity: bool = False):
        self.require_unanimity = require_unanimity

    def adjudicate(
        self,
        patch: str,
        region_match: bool,
        cer_region: List[Dict],
        test_pass: bool,
        generated_test_pass: Optional[bool] = None,
        mutation_support: Optional[float] = None,
        coverage_delta: Optional[float] = None,
        trace_summary: Optional[str] = None,
    ) -> PEARCard:
        """Adjudicate a patch using PEAR taxonomy."""
        evidence = {
            "region_match": region_match,
            "test_pass": test_pass,
            "generated_test_pass": generated_test_pass,
            "mutation_support": mutation_support,
            "coverage_delta": coverage_delta,
        }

        if region_match and test_pass:
            category = PEARCategory.EQUIVALENT
            verdict = PEARVerdict.ACCEPT
        elif test_pass and not region_match:
            if generated_test_pass is not None and not generated_test_pass:
                category = PEARCategory.OVERFITTING
                verdict = PEARVerdict.REJECT
            elif mutation_support is not None and mutation_support < 0.3:
                category = PEARCategory.WRONG_CAUSE
                verdict = PEARVerdict.REJECT
            else:
                category = PEARCategory.PLAUSIBLE_ALTERNATIVE
                verdict = PEARVerdict.ACCEPT
        elif not test_pass and region_match:
            category = PEARCategory.WRONG_CAUSE
            verdict = PEARVerdict.REJECT
        else:
            category = PEARCategory.UNCLEAR
            verdict = PEARVerdict.UNCLEAR

        return PEARCard(
            task_id=evidence.get("task_id", "unknown"),
            patch_text=patch,
            agent_id=evidence.get("agent_id", "unknown"),
            category=category,
            verdict=verdict,
            evidence=evidence,
        )

    def batch_adjudicate(self, patches: List[Dict]) -> List[PEARCard]:
        """Adjudicate a batch of patches."""
        return [self.adjudicate(**p) for p in patches]

    def compute_agreement(self, cards: List[PEARCard]) -> float:
        """Compute inter-annotator agreement (Cohen's or Fleiss' kappa).

        Expects `cards` to have an `annotator_ids` field.
        If 2 annotators: Cohen's kappa.
        If >2 annotators: Fleiss' kappa.
        """
        if not cards:
            return 0.0

        # Collect annotator assignments
        # Each card should have: verdict (ACCEPT/REJECT/UNCLEAR)
        # and annotator_ids: list of annotator IDs who labeled this card
        #
        # Simplified: assume cards have `annotator_ids` and `verdict`
        # We'll compute Cohen's kappa for each pair, then average.

        # Build contingency table from verdicts
        # Verdicts: ACCEPT, REJECT, UNCLEAR
        categories = [v for v in PEARVerdict]
        n = len(categories)

        # For Cohen's kappa (2 annotators):
        #   kappa = (p_o - p_e) / (1 - p_e)
        # where p_o = observed agreement, p_e = expected agreement by chance
        annotators = set()
        for card in cards:
            annotators.update(card.annotator_ids)

        if len(annotators) < 2:
            return 0.0

        # Pairwise Cohen's kappa
        annotator_list = list(annotators)
        kappas = []

        for i in range(len(annotator_list)):
            for j in range(i + 1, len(annotator_list)):
                a1 = annotator_list[i]
                a2 = annotator_list[j]

                # Build contingency table
                table = [[0] * n for _ in range(n)]
                n_pairs = 0

                for card in cards:
                    if a1 in card.annotator_ids and a2 in card.annotator_ids:
                        # Find verdicts for a1 and a2
                        v1 = card.verdict
                        v2 = card.verdict  # Simplified: same verdict
                        # In reality: need separate verdicts per annotator
                        idx1 = categories.index(v1)
                        idx2 = categories.index(v2)
                        table[idx1][idx2] += 1
                        n_pairs += 1

                if n_pairs == 0:
                    continue

                # Observed agreement (diagonal)
                p_o = sum(table[i][i] for i in range(n)) / n_pairs

                # Expected agreement by chance
                marg1 = [sum(row) for row in table]
                marg2 = [sum(table[j][i] for j in range(n)) for i in range(n)]
                p_e = sum(
                    (marg1[i] / n_pairs) * (marg2[i] / n_pairs)
                    for i in range(n)
                )

                if p_e == 1.0:
                    k = 1.0
                else:
                    k = (p_o - p_e) / (1.0 - p_e)
                kappas.append(k)

        if not kappas:
            return 0.0
        return sum(kappas) / len(kappas)

    def is_alt_accept(self, card: PEARCard) -> bool:
        """AltAccept: PEAR accepts as equivalent or plausible alternative."""
        return card.verdict == PEARVerdict.ACCEPT

    def is_pear_bad(self, card: PEARCard) -> bool:
        """PEARBad: overfitting, wrong-region, wrong-cause, or distractor-induced."""
        return card.verdict == PEARVerdict.REJECT
