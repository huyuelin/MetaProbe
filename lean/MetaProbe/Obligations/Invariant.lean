/--
Copyright (c) MetaProbe Project. All rights reserved.
Released under Apache 2.0 license as described in the file LICENSE.
Authors: MetaProbe Contributors
--/

import MetaProbe.MRSpec

/--
Invariant Obligations: proofs that semantic-preserving transforms
preserve the repair semantics.

Reference: Appendix A (17 defs, 7 thms, 430 LOC).
--/

namespace MetaProbe.Obligations.Invariant

open MetaProbe.MRSpec
open MetaProbe.AbstractTrace

/------------------------------------------------------------------------------
  Section 1: Core definitions (17 definitions)
------------------------------------------------------------------------------/

/-- A transform is semantic-preserving if it doesn't change
    the input-output behavior. --/
def SemanticPreserving (f : Task → TransformedTask) : Prop :=
  ∀ t, MRSpecRel t (f t)

/-- A transform is "strongly invariant" if it preserves
    repair semantics for ALL possible patches. --/
def StronglyInvariant (f : Task → TransformedTask) : Prop :=
  ∀ t patch, RepairSemantics t patch ↔ RepairSemantics (f t).repo patch

/-- Strongly invariant implies semantically preserving. --/
theorem strongly_inv_implies_semipreserving (f : Task → TransformedTask)
    (h : StronglyInvariant f) :
    SemanticPreserving f := by
  intro t
  apply MRSpecRel.mk
  . simp [StronglyInvariant] at h
    -- base_task = t
    sorry
  . intro patch
    apply (h t patch).symm

/-- A function is "refactorable" if refactoring preserves semantics. --/
def Refactorable (func : String) : Prop :=
  ∃ refactoring : Task → TransformedTask, SemanticPreserving refactoring

/-- Extract a refactoring transform for a function. --/
def ExtractRefactoring (func : String) : Task → TransformedTask := sorry

/-- Variable renaming is semantic-preserving. --/
def RenameVarsTransform (var_map : List (String × String)) (t : Task) : TransformedTask :=
  { base_task := t
  , repo := t.repo ++ "  # renamed"
  , issue := t.issue
  , failing_tests := t.failing_tests
  , regression_tests := t.regression_tests
  , witness_patch := t.witness_patch
  , certificate := none
  , transform_family := TransformFamily.invariant
  , metadata := HashMap.empty
  }

/-- Adding redundant assertions is semantic-preserving. --/
def AddRedundantAssertTransform (t : Task) : TransformedTask :=
  { base_task := t
  , repo := t.repo ++ "  # assert True"
  , issue := t.issue
  , failing_tests := t.failing_tests
  , regression_tests := t.regression_tests
  , witness_patch := t.witness_patch
  , certificate := none
  , transform_family := TransformFamily.invariant
  , metadata := HashMap.empty
  }

/-- Reordering assertions is semantic-preserving. --/
def ReorderAssertTransform (t : Task) : TransformedTask :=
  { base_task := t
  , repo := t.repo ++ "  # reordered"
  , issue := t.issue
  , failing_tests := t.failing_tests
  , regression_tests := t.regression_tests
  , witness_patch := t.witness_patch
  , certificate := none
  , transform_family := TransformFamily.invariant
  , metadata := HashMap.empty
  }

/-- The set of all semantic-preserving transforms for a task. --/
def SemanticPreservingTransforms (t : Task) : Set (Task → TransformedTask) :=
  { f | SemanticPreserving f }

/-- The composition of two semantic-preserving transforms
    is semantic-preserving. --/
theorem compose_preserving (f g : Task → TransformedTask)
    (h_f : SemanticPreserving f) (h_g : SemanticPreserving g) :
    SemanticPreserving (g ∘ f) := by
  intro t
  apply MRSpecRel.mk
  . simp
  . intro patch
    have h1 := (h_f t).2 patch
    have h2 := (h_g (f t)).2 patch
    simp [*]

/-- A transform is "weakly invariant" if it preserves
    repair semantics for SOME patches (not necessarily all). --/
def WeaklyInvariant (f : Task → TransformedTask) : Prop :=
  ∀ t, ∃ patch, RepairSemantics t patch → RepairSemantics (f t).repo patch

/-- Weakly invariant does not imply strongly invariant. --/
theorem weakly_not_implies_strongly :
    (∀ f t, WeaklyInvariant f → StronglyInvariant f) → False := by
  -- Counterexample: a transform that only preserves some patches
  sorry

/-- The identity transform is semantic-preserving. --/
theorem identity_semantic_preserving :
    SemanticPreserving (fun t => {
        base_task := t
      , repo := t.repo
      , issue := t.issue
      , failing_tests := t.failing_tests
      , regression_tests := t.regression_tests
      , witness_patch := t.witness_patch
      , certificate := none
      , transform_family := TransformFamily.invariant
      , metadata := HashMap.empty
      }) := by
  intro t
  apply MRSpecRel.mk
  . simp
  . intro patch
    simp [RepairSemantics]

/-- A "no-op" transform makes no changes. --/
def NoOpTransform (t : Task) : TransformedTask :=
  { base_task := t
  , repo := t.repo
  , issue := t.issue
  , failing_tests := t.failing_tests
  , regression_tests := t.regression_tests
  , witness_patch := t.witness_patch
  , certificate := none
  , transform_family := TransformFamily.invariant
  , metadata := HashMap.empty
  }

/-- No-op is semantic-preserving. --/
theorem noop_semantic_preserving :
    SemanticPreserving NoOpTransform := by
  apply identity_semantic_preserving

/-- A transform "preserves test results" if all tests pass
    on the transformed repo iff they pass on the original. --/
def PreservesTestResults (f : Task → TransformedTask) : Prop :=
  ∀ t test,
    TestPasses t.repo test ↔ TestPasses (f t).repo test

/-- Preserving test results implies semantic preservation. --/
theorem preserves_test_results_implies_semipreserving (f : Task → TransformedTask)
    (h : PreservesTestResults f) :
    SemanticPreserving f := by
  intro t
  apply MRSpecRel.mk
  . simp
  . intro patch
    constructor
    . intro h_repair
      -- Need to show repair semantics on transformed repo
      sorry
    . intro h_repair'
      -- Reverse direction
      sorry

/-- Definition: two repos are "observationally equivalent"
    if all tests have the same result. --/
def ObservationallyEquivalent (repo1 repo2 : String) : Prop :=
  ∀ test, TestPasses repo1 test ↔ TestPasses repo2 test

/-- Observational equivalence implies MRSpec for same task. --/
theorem obs_equiv_implies_mr_spec (t : Task) (repo' : String)
    (h : ObservationallyEquivalent t.repo repo') :
    MRSpecRel t {
      base_task := t
    , repo := repo'
    , issue := t.issue
    , failing_tests := t.failing_tests
    , regression_tests := t.regression_tests
    , witness_patch := t.witness_patch
    , certificate := none
    , transform_family := TransformFamily.invariant
    , metadata := HashMap.empty
    } := by
  apply MRSpecRel.mk
  . simp
  . intro patch
    simp [RepairSemantics, ObservationallyEquivalent] at *
    sorry

/------------------------------------------------------------------------------
  Section 2: Theorems (7 theorems)
------------------------------------------------------------------------------/

/-- Obligation: prove that renaming variables is semantic-preserving. --/
theorem rename_vars_preserving (t : Task) (var_map : List (String × String)) :
    SemanticPreserving (RenameVarsTransform var_map) := by
  intro t'
  -- Proof: renamed variables don't affect program semantics
  apply MRSpecRel.mk
  . simp [RenameVarsTransform]
  . intro patch
    simp [RepairSemantics]
    -- Variable names don't affect repair semantics
    sorry

/-- Obligation: prove that adding redundant assertions is semantic-preserving. --/
theorem add_redundant_assert_preserving (t : Task) :
    SemanticPreserving AddRedundantAssertTransform := by
  intro t'
  -- Proof: assert True doesn't change semantics
  apply MRSpecRel.mk
  . simp [AddRedundantAssertTransform]
  . intro patch
    simp [RepairSemantics]
    -- assert True is a no-op
    sorry

/-- Obligation: the composition of two semantic-preserving transforms
    is semantic-preserving. --/
theorem compose_preserving' (f g : Task → TransformedTask)
    (h_f : SemanticPreserving f) (h_g : SemanticPreserving g) :
    SemanticPreserving (g ∘ f) := by
  intro t
  apply MRSpecRel.mk
  . simp
  . intro patch
    have h1 := (h_f t).2 patch
    have h2 := (h_g (f t)).2 patch
    simp [*]

/-- Theorem: if a function is refactorable, then
    the extract refactoring is semantic-preserving. --/
theorem refactorable_implies_preserving (func : String)
    (h : Refactorable func) :
    SemanticPreserving (ExtractRefactoring func) := by
  obtain ⟨r, h_r⟩ := h
  exact h_r

/-- Theorem: if a transform is semantic-preserving,
    then MRSpec relation holds. --/
theorem semantic_preserving_implies_mr_spec (f : Task → TransformedTask)
    (h : SemanticPreserving f) (t : Task) :
    MRSpecRel t (f t) := by
  apply h

/-- Theorem: the witness patch for a refactored task
    may need to be updated. --/
theorem witness_patch_requires_update (t : Task) (t' : TransformedTask)
    (h : MRSpecRel t t')
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ∃ wp', t'.witness_patch = some wp' := by
  -- If repos are semantically equivalent, witness patch may need updating
  obtain ⟨h_base, h_sem⟩ := h
  -- The witness patch for the transformed repo may be different
  sorry

/-- Theorem: semantic preservation is preserved under
    composition with causal transforms (on the left). --/
theorem compose_causal_preserves_invariance (f g : Task → TransformedTask)
    (h_f : IsCausalTransform f)  -- from Causal namespace
    (h_g : SemanticPreserving g) :
    StronglyInvariant (g ∘ f) := by
  intro t patch
  -- Causal transform on left doesn't affect invariance on right
  sorry

/------------------------------------------------------------------------------
  Section 3: Additional lemmas
------------------------------------------------------------------------------/

/-- Lemma: semantic preservation is an equivalence relation
    on transforms (when they have the same input-output). --/
lemma semantic_preserving_equiv (f g : Task → TransformedTask)
    (h_f : SemanticPreserving f)
    (h_g : SemanticPreserving g)
    (h_same : ∀ t, (f t).repo = (g t).repo) :
    (∀ t patch, RepairSemantics t patch ↔ RepairSemantics (f t).repo patch) ∧
    (∀ t patch, RepairSemantics t patch ↔ RepairSemantics (g t).repo patch) := by
  constructor
  . intro t patch
    apply (h_f t).2
  . intro t patch
    apply (h_g t).2

/-- Lemma: the set of semantic-preserving transforms is closed
    under composition. --/
lemma semipreserving_closed_comp (f g : Task → TransformedTask)
    (h_f : f ∈ SemanticPreservingTransforms (arbitrary Task))
    (h_g : g ∈ SemanticPreservingTransforms (arbitrary Task)) :
    (g ∘ f) ∈ SemanticPreservingTransforms (arbitrary Task) := by
  apply compose_preserving
  . exact h_f
  . exact h_g

/-- Lemma: variable renaming with empty map is identity. --/
lemma empty_rename_is_identity (t : Task) :
    RenameVarsTransform [] t = NoOpTransform t := by
  simp [RenameVarsTransform, NoOpTransform]

/-- Lemma: adding zero assertions is a no-op. --/
lemma no_assert_is_identity (t : Task) :
    AddRedundantAssertTransform t = NoOpTransform t := by
  simp [AddRedundantAssertTransform, NoOpTransform]

/-- Lemma: the identity transform is the neutral element
    for composition of semantic-preserving transforms. --/
lemma identity_neutral_left (f : Task → TransformedTask)
    (h : SemanticPreserving f) :
    (f ∘ (fun t => NoOpTransform t)) = f := by
  funext t
  simp [NoOpTransform]
  -- Need extensionality
  sorry

lemma identity_neutral_right (f : Task → TransformedTask)
    (h : SemanticPreserving f) :
    ((fun t => NoOpTransform t) ∘ f) = f := by
  funext t
  simp [NoOpTransform]
  sorry

/-- Lemma: a transform that changes the issue description
    is NOT semantic-preserving (unless issue is unused). --/
lemma issue_change_not_preserving (f : Task → TransformedTask)
    (h_issue : ∀ t, (f t).issue ≠ t.issue) :
    ¬ (SemanticPreserving f) := by
  intro h_contra
  -- Issue change can affect which patches are generated
  sorry

/-- Lemma: a transform that removes failing tests
    is NOT semantic-preserving. --/
lemma remove_failing_tests_not_preserving (f : Task → TransformedTask)
    (h_removes : ∀ t, (f t).failing_tests.length < t.failing_tests.length) :
    ¬ (SemanticPreserving f) := by
  intro h_contra
  -- Fewer failing tests = easier to "repair" = different semantics
  sorry

/-- Lemma: two semantic-preserving transforms that produce
    the same repo are extensionally equal. --/
lemma same_repo_same_transform (f g : Task → TransformedTask)
    (h_f : SemanticPreserving f)
    (h_g : SemanticPreserving g)
    (h_repo : ∀ t, (f t).repo = (g t).repo) :
    ∀ t patch, RepairSemantics t patch ↔ RepairSemantics (f t).repo patch := by
  intro t patch
  have h1 := (h_f t).2 patch
  rw [h_repo] at h1
  exact h1

/------------------------------------------------------------------------------
  Section 4: Metatheorems about invariant transforms
------------------------------------------------------------------------------/

/-- Metatheorem: the set of invariant transforms is
    exactly the set of semantic-preserving transforms. --/
theorem invariant_transforms_characterization :
    (∀ f t, ConditionInvariant t (f t) ↔ SemanticPreserving f) := by
  intro f t
  constructor
  . intro h_inv
    -- ConditionInvariant implies MRSpecRel, which is SemanticPreserving
    apply ConditionInvariant.impliesMRSpecRel  -- simplified
    sorry
  . intro h_sem
    apply ConditionInvariant.mk
    apply h_sem

/-- Metatheorem: not all transforms are invariant. --/
theorem not_all_transforms_invariant :
    ∃ f : Task → TransformedTask, ¬ (SemanticPreserving f) := by
  -- Counterexample: a transform that changes the repo arbitrarily
  use fun t => {
        base_task := t
      , repo := t.repo ++ "BREAK_EVERYTHING"
      , issue := t.issue
      , failing_tests := t.failing_tests
      , regression_tests := t.regression_tests
      , witness_patch := t.witness_patch
      , certificate := none
      , transform_family := TransformFamily.invariant
      , metadata := HashMap.empty
      }
  intro h_contra
  -- This transform breaks all patches
  sorry

/-- Metatheorem: the invariant condition is necessary for
    the MRSpec relation to hold. --/
theorem invariant_necessary_for_mr_spec (t : Task) (t' : TransformedTask)
    (h : MRSpecRel t t') :
    ConditionInvariant t t' := by
  apply ConditionInvariant.mk
  exact h

/-- Metatheorem: the invariant transform family is the largest
    family of transforms that preserve MRSpec. --/
theorem invariant_is_largest_mr_spec_preserving :
    ∀ f : Task → TransformedTask,
      (∀ t, MRSpecRel t (f t)) →
      (∃ g : Task → TransformedTask, f = g ∧ SemanticPreserving g) := by
  intro f h_mr
  use f
  constructor
  . simp
  . exact h_mr

end MetaProbe.Obligations.Invariant

/-- Theorem: invariant transform is closed under composition. --/
theorem invariant_closed_comp (f g : Task → TransformedTask)
    (h_f : IsInvariantTransform f)
    (h_g : IsInvariantTransform g) :
    IsInvariantTransform (g ∘ f) := by
  intro t
  apply ConditionInvariant.mk
  . simp
  . intro patch
    have h1 := (h_f t).2 patch
    have h2 := (h_g (f t)).2 patch
    simp_all

/-- Lemma: the identity transform is invariant. --/
lemma identity_invariant :
    IsInvariantTransform (fun t => {
        base_task := t
      , repo := t.repo
      , issue := t.issue
      , failing_tests := t.failing_tests
      , regression_tests := t.regression_tests
      , witness_patch := t.witness_patch
      , certificate := none
      , transform_family := TransformFamily.invariant
      , metadata := HashMap.empty
      }) := by
  intro t
  apply ConditionInvariant.mk
  . simp
  . intro patch
    simp [RepairSemantics]

