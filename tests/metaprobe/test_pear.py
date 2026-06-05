"""Unit tests for metaprobe/pear.py."""

import sys
import os

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))

import pytest

from metaprobe.pear import PEARAdjudicator, PEARCard, PEARCategory, PEARVerdict


class TestPEARAdjudicator:
    def test_init(self):
        adj = PEARAdjudicator()
        assert adj.require_unanimity is False

    def test_init_strict(self):
        adj = PEARAdjudicator(require_unanimity=True)
        assert adj.require_unanimity is True


class TestAdjudicate:
    def test_region_match_and_test_pass(self):
        adj = PEARAdjudicator()
        card = adj.adjudicate(
            patch="def f(): pass",
            region_match=True,
            cer_region=[],
            test_pass=True,
        )
        assert card.category == PEARCategory.EQUIVALENT
        assert card.verdict == PEARVerdict.ACCEPT

    def test_test_pass_no_region_match(self):
        adj = PEARAdjudicator()
        card = adj.adjudicate(
            patch="def f(): pass",
            region_match=False,
            cer_region=[],
            test_pass=True,
            generated_test_pass=False,
            mutation_support=0.2,
        )
        # generated_test_pass=False -> OVERFITTING takes priority
        assert card.category == PEARCategory.OVERFITTING
        assert card.verdict == PEARVerdict.REJECT

    def test_no_test_pass_region_match(self):
        adj = PEARAdjudicator()
        card = adj.adjudicate(
            patch="def f(): pass",
            region_match=True,
            cer_region=[],
            test_pass=False,
        )
        assert card.category == PEARCategory.WRONG_CAUSE
        assert card.verdict == PEARVerdict.REJECT


class TestComputeAgreement:
    def test_empty_list(self):
        adj = PEARAdjudicator()
        k = adj.compute_agreement([])
        assert k == 0.0

    def test_single_annotator(self):
        adj = PEARAdjudicator()
        cards = [
            PEARCard(
                task_id="t1",
                patch_text="p1",
                agent_id="a1",
                annotator_ids=["ann1"],
                verdict=PEARVerdict.ACCEPT,
            ),
        ]
        k = adj.compute_agreement(cards)
        assert k == 0.0

    def test_two_annotators_perfect(self):
        adj = PEARAdjudicator()
        cards = [
            PEARCard(
                task_id="t1",
                patch_text="p1",
                agent_id="a1",
                annotator_ids=["ann1", "ann2"],
                verdict=PEARVerdict.ACCEPT,
            ),
            PEARCard(
                task_id="t2",
                patch_text="p2",
                agent_id="a1",
                annotator_ids=["ann1", "ann2"],
                verdict=PEARVerdict.ACCEPT,
            ),
        ]
        k = adj.compute_agreement(cards)
        # Perfect agreement -> kappa = 1.0
        assert k == 1.0

    def test_two_annotators_disagree(self):
        adj = PEARAdjudicator()
        cards = [
            PEARCard(
                task_id="t1",
                patch_text="p1",
                agent_id="a1",
                annotator_ids=["ann1"],
                verdict=PEARVerdict.ACCEPT,
            ),
            PEARCard(
                task_id="t1",
                patch_text="p1",
                agent_id="a1",
                annotator_ids=["ann2"],
                verdict=PEARVerdict.REJECT,
            ),
        ]
        k = adj.compute_agreement(cards)
        # Disagreement -> kappa < 1.0
        assert k < 1.0

    def test_not_hardcoded(self):
        """Verify we're not returning hardcoded 0.85."""
        adj = PEARAdjudicator()
        cards = [
            PEARCard(
                task_id="t1",
                patch_text="p1",
                agent_id="a1",
                annotator_ids=["ann1", "ann2"],
                verdict=PEARVerdict.ACCEPT,
            ),
        ]
        k = adj.compute_agreement(cards)
        assert k != 0.85, "Still using hardcoded value!"


class TestIsAltAccept:
    def test_accept(self):
        adj = PEARAdjudicator()
        card = PEARCard(
            task_id="t1",
            patch_text="p1",
            agent_id="a1",
            verdict=PEARVerdict.ACCEPT,
        )
        assert adj.is_alt_accept(card) is True

    def test_reject(self):
        adj = PEARAdjudicator()
        card = PEARCard(
            task_id="t1",
            patch_text="p1",
            agent_id="a1",
            verdict=PEARVerdict.REJECT,
        )
        assert adj.is_alt_accept(card) is False


class TestIsPEARBad:
    def test_overfitting(self):
        adj = PEARAdjudicator()
        card = PEARCard(
            task_id="t1",
            patch_text="p1",
            agent_id="a1",
            verdict=PEARVerdict.REJECT,
            category=PEARCategory.OVERFITTING,
        )
        assert adj.is_pear_bad(card) is True

    def test_accept_not_bad(self):
        adj = PEARAdjudicator()
        card = PEARCard(
            task_id="t1",
            patch_text="p1",
            agent_id="a1",
            verdict=PEARVerdict.ACCEPT,
        )
        assert adj.is_pear_bad(card) is False
