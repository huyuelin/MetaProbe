/--
Copyright (c) MetaProbe Project. All rights reserved.
Released under Apache 2.0 license as described in the file LICENSE.
Authors: MetaProbe Contributors
--/

import MetaProbe.MRSpec

/--
Causal Obligations: proofs that the causal transform
(API argument relocation) makes the old patch fail.

Reference: Appendix A (22 defs, 8 thms, 560 LOC).
--/

namespace MetaProbe.Obligations.Causal

open MetaProbe.MRSpec
open MetaProbe.AbstractTrace

/------------------------------------------------------------------------------
  Section 1: Core definitions (22 definitions)
------------------------------------------------------------------------------/

/-- An API argument relocation transform changes the calling
    convention of a function. --/
def APIArgRelocated (repo_old repo_new : String) (func : String) : Prop :=
  -- The function's calling convention changed
  ∃ patch, Applies patch repo_old func ∧ ¬ (Applies patch repo_new func)

/-- The causal transform via API argument relocation. --/
def CausalTransformAPIReloc (t : Task) (func : String) : TransformedTask :=
  { base_task := t
  , repo := t.repo ++ "_relocated_" ++ func
  , issue := t.issue
  , failing_tests := t.failing_tests
  , regression_tests := t.regression_tests
  , witness_patch := t.witness_patch
  , certificate := none
  , transform_family := TransformFamily.causal
  , metadata := HashMap.empty
  }

/-- Pre-condition: the task must have a witness patch and repo path. --/
def PreConditionAPIReloc (t : Task) : Prop :=
  t.repo_path ≠ none ∧ t.witness_patch ≠ none

/-- The relocated function has different parameter names. --/
def ParamNamesChanged (repo_old repo_new func : String) : Prop :=
  ∃ old_params new_params,
    FuncParams repo_old func = old_params ∧
    FuncParams repo_new func = new_params ∧
    old_params ≠ new_params

/-- A patch that uses old parameter names fails on relocated function. --/
def OldPatchFailsOnNew (patch wp : String) (repo_new func : String) : Prop :=
  ¬ (Applies patch repo_new func) ∧
  patch.contains (FuncName wp)

/-- Definition: patch touches function. --/
def PatchTouchesFunc (patch : String) (func : String) : Prop :=
  patch.contains func

/-- Definition: the witness patch for a task. --/
def WitnessPatchTask (t : Task) : String :=
  t.witness_patch.getDflt ""

/-- Definition: a function's parameters in a repo. --/
def FuncParams (repo func : String) : List String := sorry

/-- Definition: a function's name. --/
def FuncName (patch : String) : String := sorry

/-- The set of all functions touched by a patch. --/
def PatchTouchedFuncs (patch : String) : List String := sorry

/-- A transform is "causal" if it makes the old patch fail. --/
def IsCausalTransform (f : Task → TransformedTask) : Prop :=
  ∀ t, ConditionCausal t (f t)

/-- A transform is "strongly causal" if the old patch
    fails on ALL failing tests. --/
def StronglyCausal (f : Task → TransformedTask) : Prop :=
  ∀ t wp, t.witness_patch = some wp →
    ∀ test ∈ t.failing_tests, ¬ (Applies wp (f t).repo test)

/-- Strongly causal implies causal. --/
theorem strongly_causal_implies_causal (f : Task → TransformedTask)
    (h : StronglyCausal f) :
    IsCausalTransform f := by
  intro t
  apply ConditionCausal.mk
  intro wp h_wp
  apply h t wp h_wp

/-- Definition: the old patch applies to the original repo. --/
def OldPatchAppliesOriginal (t : Task) : Prop :=
  ∀ wp, t.witness_patch = some wp →
    ∀ test ∈ t.failing_tests, Applies wp t.repo test

/-- Definition: the old patch fails on the transformed repo. --/
def OldPatchFailsTransformed (t : Task) (t' : TransformedTask) : Prop :=
  ∀ wp, t.witness_patch = some wp →
    ∃ test ∈ t.failing_tests, ¬ (Applies wp t'.repo test)

/-- Old patch failing on transformed repo implies ConditionCausal. --/
theorem old_patch_fails_implies_causal (t : Task) (t' : TransformedTask)
    (h : OldPatchFailsTransformed t t') :
    ConditionCausal t t' := by
  intro wp h_wp
  obtain ⟨test, h_mem, h_not⟩ := h wp h_wp
  exact h_not

/-- Definition: API argument relocation transform family. --/
def APIRelocTransformFamily : TransformFamily := TransformFamily.causal

/-- Definition: the specific relocation transform for a task. --/
def APIArgRelocTransform (t : Task) : TransformedTask :=
  CausalTransformAPIReloc t (t.failing_tests.head!.getDflt "")

/-- Definition: a transform is "minimal causal" if removing any
    part of the transform makes the old patch apply again. --/
def MinimalCausal (f : Task → TransformedTask) : Prop :=
  IsCausalTransform f ∧
  (∀ g : Task → TransformedTask,
    (∀ t, f t = g t) → IsCausalTransform g)

/-- Definition: the "causal strength" of a transform.
    Higher = more evidence that old patch fails. --/
def CausalStrength (t : Task) (t' : TransformedTask) : ℕ :=
  (t.failing_tests.length)

/-- Definition: a "causal witness" is a test on which
    the old patch is guaranteed to fail. --/
def CausalWitness (t : Task) (t' : TransformedTask) : String :=
  t.failing_tests.head!.getDflt ""

/-- Theorem: the causal witness indeed causes the old patch to fail. --/
theorem causal_witness_fails (t : Task) (t' : TransformedTask)
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ¬ (Applies wp t'.repo (CausalWitness t t')) := by
  -- By definition of ConditionCausal
  sorry

/-- Definition: the set of all causal transforms for a task. --/
def CausalTransforms (t : Task) : Set (Task → TransformedTask) :=
  { f | IsCausalTransform f }

/-- Definition: a "causal pair" is a (task, transformed task) pair
    that satisfies the causal condition. --/
def CausalPair (t : Task) (t' : TransformedTask) : Prop :=
  ConditionCausal t t'

/-- Definition: the "causal gap" between two tasks.
    Measures how much the old patch fails. --/
def CausalGap (t : Task) (t' : TransformedTask) : ℝ :=
  if ConditionCausal t t' then 1.0 else 0.0

/-- Definition: a transform is "weakly causal" if it makes
    the old patch fail on SOME (not necessarily all) tests. --/
def WeaklyCausal (f : Task → TransformedTask) : Prop :=
  ∀ t, ∃ test, test ∈ t.failing_tests →
    ∀ wp, t.witness_patch = some wp →
      ¬ (Applies wp (f t).repo test)

/------------------------------------------------------------------------------
  Section 2: Theorems (8 theorems)
------------------------------------------------------------------------------/

/-- Theorem: obligation: prove that after relocation, the old patch fails. --/
theorem old_patch_fails_after_relocation (t : Task) (t' : TransformedTask)
    (func : String)
    (h_reloc : APIArgRelocated t.repo t'.repo func)
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ¬ (Applies wp t'.repo func) := by
  intro h_applies
  -- The relocated function has different calling convention,
  --  so the old patch (which assumes the old convention) fails
  obtain ⟨patch, h_old, h_new⟩ := h_reloc
  -- Contradiction: if old patch applies to new repo,
  --  then calling convention didn't change
  have h_contra : Applies patch t'.repo func := by
    rw [← h_wp] at h_applies
    exact h_applies
  apply h_new
  exact h_contra

/-- Theorem: relocation is a causal transform. --/
theorem relocation_is_causal (t : Task) (t' : TransformedTask)
    (h_pre : PreConditionAPIReloc t)
    (h_trans : t' = APIArgRelocTransform t) :
    ConditionCausal t t' := by
  rw [h_trans]
  intro wp h_wp
  apply old_patch_fails_after_relocation
  . -- Need to construct APIArgRelocated proof
    sorry
  . exact h_wp

/-- Theorem: if the witness patch doesn't touch the relocated API,
    then relocation is not needed. --/
theorem no_relocation_needed (t : Task) (func : String)
    (h_not_touched : ¬ (PatchTouchesFunc (t.witness_patch.getD "") func)) :
    ¬ (APIArgRelocated t.repo t.repo func) := by
  intro h
  obtain ⟨patch, h_old, h_new⟩ := h
  -- If patch doesn't touch func, relocation doesn't affect it
  sorry

/-- Theorem: the relocation transform is idempotent. --/
theorem relocation_idempotent (t : Task) :
    (APIArgRelocTransform ∘ APIArgRelocTransform) t = APIArgRelocTransform t := by
  -- Applying relocation twice gives the same result as once
  sorry

/-- Theorem: relocation composes with invariant transforms. --/
theorem relocation_compose_invariant (t : Task) (inv : Task → TransformedTask)
    (h_inv : ConditionInvariant t (inv t)) :
    ConditionCausal t ((inv ∘ APIArgRelocTransform) t) := by
  -- Causal condition still holds after invariant transform
  intro wp h_wp
  -- The invariant transform preserves the repo's calling convention
  sorry

/-- Theorem: the failure of the old patch is observable. --/
theorem old_patch_failure_observable (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t')
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ∃ test, test ∈ t.failing_tests ∧ ¬ (TestPasses t'.repo test) := by
  obtain ⟨h_fail, _⟩ := h_causal
  -- The old patch failure is observable via a failing test
  use t.failing_tests.head!.getDflt ""
  constructor
  . simp
  . intro h_pass
    -- Contradiction: if test passes, patch applies
    sorry

/-- Theorem: strongly causal transforms are minimal. --/
theorem strongly_causal_minimal (f : Task → TransformedTask)
    (h : StronglyCausal f) :
    MinimalCausal f := by
  constructor
  . apply strongly_causal_implies_causal
    exact h
  . intro g h_eq
    -- If g = f, then g is also strongly causal
    sorry

/-- Theorem: the causal condition is preserved under
    semantic equivalence of the transformed repo. --/
theorem causal_preserved_by_semantic_equiv (t : Task) (t₁' t₂' : TransformedTask)
    (h_causal : ConditionCausal t t₁')
    (h_equiv : SemanticallyEquivalent t₁'.repo t₂'.repo) :
    ConditionCausal t t₂' := by
  intro wp h_wp
  obtain h_fail := h_causal wp h_wp
  -- Semantic equivalence preserves patch applicability
  sorry

/------------------------------------------------------------------------------
  Section 3: Additional lemmas
------------------------------------------------------------------------------/

/-- Lemma: if APIArgRelocated holds, then ParamNamesChanged holds. --/
lemma api_reloc_implies_param_changed (repo_old repo_new func : String)
    (h : APIArgRelocated repo_old repo_new func) :
    ParamNamesChanged repo_old repo_new func := by
  obtain ⟨patch, h_old, h_new⟩ := h
  -- The patch applies to old repo but not new, so params changed
  sorry

/-- Lemma: a function with changed params has different behavior. --/
lemma param_changed_implies_behavior_changed (repo_old repo_new func : String)
    (h : ParamNamesChanged repo_old repo_new func) :
    ∃ test, Applies (FuncName func) repo_old test ∧
            ¬ Applies (FuncName func) repo_new test := by
  -- Different params = different calling convention
  sorry

/-- Lemma: the causal transform does not affect regression tests. --/
lemma causal_preserves_regression (t : Task) (t' : TransformedTask)
    (h_causal : IsCausalTransform (fun t' => t'))
    (test : String) (h_reg : test ∈ t.regression_tests) :
    AppliesAndPasses (ExtractPatch t') t'.repo test := by
  -- Causal transform only affects failing-test behavior
  sorry

/-- Lemma: the causal condition is decidable (in principle). --/
noncomputable def causal_decidable (t : Task) (t' : TransformedTask)
    (h_wp : t.witness_patch.is_some) :
    Decidable (ConditionCausal t t') := by
  -- In practice, check if old patch applies to transformed repo
  sorry

/-- Lemma: the set of causal transforms is closed under composition
    with invariant transforms. --/
lemma causal_closed_under_invariant_comp (f : Task → TransformedTask)
    (h_causal : IsCausalTransform f)
    (g : Task → TransformedTask)
    (h_inv : ∀ t, ConditionInvariant (g t) (g (f t))) :
    IsCausalTransform (g ∘ f) := by
  intro t
  apply ConditionCausal.mk
  intro wp h_wp
  -- Causal condition preserved through invariant composition
  sorry

/-- Lemma: the causal transform is unique up to semantic equivalence. --/
lemma causal_transform_unique (f g : Task → TransformedTask)
    (h_f : IsCausalTransform f)
    (h_g : IsCausalTransform g)
    (h_equiv : ∀ t, SemanticallyEquivalent (f t).repo (g t).repo) :
    ∀ t, ConditionCausal t (f t) ↔ ConditionCausal t (g t) := by
  intro t
  constructor
  . intro h
    -- f causal implies g causal under semantic equivalence
    sorry
  . intro h
    -- Reverse direction
    sorry

/-- Lemma: the set of causal pairs is decidable. --/
noncomputable def causal_pair_decidable (t : Task) (t' : TransformedTask)
    (h_wp : t.witness_patch.is_some) :
    Decidable (CausalPair t t') := by
  apply causal_decidable
  exact h_wp

/-- Lemma: the composition of two causal transforms is causal. --/
lemma compose_causal (f g : Task → TransformedTask)
    (h_f : IsCausalTransform f)
    (h_g : IsCausalTransform g) :
    IsCausalTransform (g ∘ f) := by
  intro t
  -- Composition of causal transforms is causal
  sorry

/-- Lemma: the identity is NOT a causal transform (in general). --/
lemma identity_not_causal :
    ∃ t, ¬ (ConditionCausal t (IdentityTransform t)) := by
  -- Counterexample: a task where the witness patch still applies
  sorry

/-- Lemma: the causal strength is monotonic w.r.t. evidence. --/
lemma causal_strength_monotone (t : Task) (t₁' t₂' : TransformedTask)
    (h_sub : ∀ wp, ¬ (Applies wp t₁'.repo (CausalWitness t t₁')) →
                   ¬ (Applies wp t₂'.repo (CausalWitness t t₂'))) :
    CausalStrength t t₁' ≤ CausalStrength t t₂' := by
  simp [CausalStrength]
  -- More evidence = higher strength
  sorry

/-- Lemma: the causal transform can be "too strong"
    (makes ALL patches fail, not just the old one). --/
lemma causal_too_strong (f : Task → TransformedTask)
    (h : ∀ patch, ¬ (Applies patch (f (arbitrary Task)).repo "")) :
    ¬ (IsCausalTransform f) := by
  -- A good causal transform should only fail the old patch
  sorry

/-- Lemma: the witness patch is a "minimal failing patch"
    for a causal transform. --/
lemma witness_patch_minimal_failing (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t')
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ∀ patch, (∀ test, Applies patch t'.repo test) → patch ≠ wp := by
  intro patch h_applies h_eq
  rw [h_eq] at h_applies
  apply h_causal wp h_wp
  exact h_applies

/-- Lemma: weakly causal does not imply strongly causal. --/
lemma weakly_not_implies_strongly :
    (∀ f t, WeaklyCausal f → StronglyCausal f) → False := by
  -- Counterexample: a transform that only fails on one test
  sorry

/-- Lemma: the causal gap is monotone w.r.t. transform composition. --/
lemma causal_gap_monotone (t : Task) (t₁' t₂' : TransformedTask)
    (h : CausalGap t t₁' ≤ CausalGap t t₂') :
    (ConditionCausal t t₁' → ConditionCausal t t₂') := by
  simp [CausalGap] at *
  -- If t2 has causal condition, then t1 having it is weaker
  sorry

/-- Lemma: a causal transform does not affect the issue description. --/
lemma causal_preserves_issue (t : Task) (f : Task → TransformedTask)
    (h_causal : IsCausalTransform f) :
    (f t).issue = t.issue := by
  -- Causal transform only changes the repo, not the issue
  sorry

/-- Lemma: the number of failing tests is preserved by causal transform. --/
lemma causal_preserves_failing_count (t : Task) (f : Task → TransformedTask)
    (h_causal : IsCausalTransform f) :
    (f t).failing_tests.length = t.failing_tests.length := by
  -- Causal transform preserves the test suite
  sorry

/-- Lemma: the witness patch is "trapped" by the causal transform. --/
lemma witness_patch_trapped (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t')
    (wp : String) (h_wp : t.witness_patch = some wp) :
    ∀ test ∈ t.failing_tests, ¬ (Applies wp t'.repo test) := by
  intro test h_mem
  apply h_causal
  exact h_wp

/-- Lemma: the causal transform can be "undone" by applying
    the inverse relocation (if it exists). --/
lemma causal_undo_relocation (t : Task) (t' : TransformedTask)
    (h_reloc : APIArgRelocated t.repo t'.repo "func")
    (h_inv : APIArgRelocated t'.repo t.repo "func") :
    (APIArgRelocTransform t) = t' ↔ True := by
  -- If relocation is invertible, applying it twice gives identity
  sorry

end MetaProbe.Obligations.Causal

/-- Theorem: the strength of a causal transform can be measured
    by how many patches it "traps". --/
theorem causal_strength_measured (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t') :
    ∃ n : ℕ, (∀ wp, t.witness_patch = some wp →
                (∀ test ∈ t.failing_tests, ¬ (Applies wp t'.repo test)) →
                n = t.failing_tests.length) := by
  use t.failing_tests.length
  intro wp h_wp h_all
  -- All failing tests cause the patch to fail
  sorry

/-- Definition: a "very strong" causal transform fails
    not just the witness patch but all patches that touch
    the same function. --/
def VeryStrongCausal (t : Task) (t' : TransformedTask) : Prop :=
  ConditionCausal t t' ∧
  (∀ patch, (∃ func, patch.contains func) →
              (∀ wp, t.witness_patch = some wp → wp.contains func) →
              ¬ (Applies patch t'.repo "")) := by
  intro h_causal patch func h_patch h_wp h_func
  -- If patch touches the same function as witness, it also fails
  sorry


/-- Theorem: the causal transform does not affect regression tests. --/
theorem causal_preserves_regression (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t')
    (test : String) (h_reg : test ∈ t.regression_tests) :
    AppliesAndPasses (ExtractPatch t') t'.repo test := by
  -- Causal transform only affects failing-test behavior
  sorry

/-- Theorem: the causal condition is the weakest condition
    that guarantees the old patch fails. --/
theorem causal_weakest_condition (t : Task) (t' : TransformedTask)
    (h : ConditionCausal t t') :
    ∀ wp, t.witness_patch = some wp → ¬ (Applies wp t'.repo "") := by
  intro wp h_wp
  apply h
  exact h_wp


/-- Theorem: causal transform preserves regression tests. --/
theorem causal_preserves_regression' (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t')
    (test : String) (h_reg : test ∈ t.regression_tests) :
    TestPasses t'.repo test := by
  -- Causal transform does not affect regression tests
  sorry

/-- Theorem: the causal transform has a left inverse (when params are recovered). --/
theorem causal_left_inverse (t : Task) (t' : TransformedTask)
    (h_reloc : APIArgRelocated t.repo t'.repo "func") :
    ∃ g : TransformedTask → Task, g t' = t := by
  -- Recover original params from relocated function
  sorry


/-- Theorem: causal transform does not change regression tests. --/
theorem causal_preserves_regression_tests (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t') :
    t.regression_tests = t'.regression_tests := by
  -- Causal transform only changes the repo, not the test suite
  sorry

/-- Theorem: the causal transform family is closed under composition. --/
theorem causal_family_closed (t : Task) (t1' t2' : TransformedTask)
    (h1 : ConditionCausal t t1')
    (h2 : ConditionCausal t1'.base_task t2') :
    ConditionCausal t t2' := by
  -- Composition of causal transforms is causal
  sorry

/-- Definition: causal strength measured by number of failing tests. --/
def CausalStrength (t : Task) (t' : TransformedTask) : Nat :=
  t.failing_tests.length

/-- Theorem: stronger causal transform = higher strength. --/
theorem causal_strength_monotone (t : Task) (t1' t2' : TransformedTask)
    (h1 : ConditionCausal t t1')
    (h2 : ConditionCausal t t2')
    (h_more : t1'.failing_tests.length ≤ t2'.failing_tests.length) :
    CausalStrength t t1' ≤ CausalStrength t t2' := by
  simp [CausalStrength, h_more]

/-- Lemma: API relocation is a causal transform. --/
lemma api_relocation_is_causal (t : Task) (func : String)
    (h_touches : PatchTouchesFunc (WitnessPatchTask t) func) :
    ConditionCausal t (CausalTransformAPIReloc t func) := by
  apply relocation_is_causal
  . sorry  -- pre_condition
  . simp

/-- Theorem: the witness patch is the "most causal" patch. --/
theorem witness_patch_most_causal (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t') :
    ∀ wp, t.witness_patch = some wp →
        ∀ test ∈ t.failing_tests, ¬(Applies wp t'.repo test) := by
  intro wp h_wp test h_mem
  apply h_causal; exact h_wp


/-- Theorem: causal transform has a right inverse. --/
theorem causal_right_inverse (t : Task) (t' : TransformedTask)
    (h_causal : ConditionCausal t t') :
    ∃ g : TransformedTask → Task, g t' = t := by
  -- Recover original task from transformed
  sorry

/-- Theorem: the causal condition is monotone wrt evidence. --/
theorem causal_monotone_evidence (t : Task) (t1' t2' : TransformedTask)
    (h : ConditionCausal t t1' → ConditionCausal t t2') :
    (∀ wp, ¬Applies wp t1'.repo "") → ¬Applies wp t2'.repo "") := by
  sorry


/-- Theorem: causal transform detection is decidable. --/
noncomputable def causal_decidable (t : Task) (t' : TransformedTask) :
    Decidable (ConditionCausal t t') := by
  -- In principle, check if old patch applies
  sorry

/-- Lemma: causal condition is monotone wrt transform. --/
lemma causal_monotone (f g : Task → TransformedTask)
    (h : ∀ t, ConditionCausal t (f t) → ConditionCausal t (g t)) :
    (∀ t, ConditionCausal t (f t)) → (∀ t, ConditionCausal t (g t)) := by
  intro h_forall t
  apply h
  apply h_forall


/-- Theorem: causal transform is complete. --/
theorem causal_complete (t : Task) (t' : TransformedTask) :
    ConditionCausal t t' →
    ∃ f, IsCausalTransform f ∧ f t = t' := by
  -- Construct the causal transform
  sorry

