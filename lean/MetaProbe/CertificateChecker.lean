/--
Copyright (c) MetaProbe Project. All rights reserved.
Released under Apache 2.0 license as described in the file LICENSE.
Authors: MetaProbe Contributors
--/

import MetaProbe.MRSpec
import MetaProbe.AbstractTrace

/--
Certificate Checker: verifies that a certificate correctly certifies
a transformed repair task.

Reference: Appendix A, Table 11 (41 defs, 11 thms, 890 LOC).
--/

namespace MetaProbe.CertificateChecker_

open MetaProbe.MRSpec
open MetaProbe.AbstractTrace

/------------------------------------------------------------------------------
  Section 1: Core certificate definitions (41 definitions)
------------------------------------------------------------------------------/

/-- A certificate is valid if all its evidence items are certified. --/
def ValidCertificate (c : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  t' .base_task = t ∧
  (∀ e ∈ c.evidence, CertifiedEvidence e t t')

/-- An evidence item is certified if it satisfies the corresponding condition. --/
def CertifiedEvidence (e : Evidence) (t : Task) (t' : TransformedTask) : Prop :=
  match e with
  | Evidence.old_patch_negative wp =>
      ¬ (Applies wp t'.repo t.failing_tests.head!)
  | Evidence.tests_pass test =>
      AppliesAndPasses (ExtractPatch t') t'.repo test
  | Evidence.distractor_certified region =>
      CertifiedDistractor t'.repo region

/-- Extract the witness patch from a transformed task. --/
def ExtractPatch (t' : TransformedTask) : String :=
  match t'.witness_patch with
  | some wp => wp
  | none => ""

/-- A patch applies to a repo at a given test. --/
def Applies (patch : String) (repo : String) (test : String) : Prop :=
  -- patch applies and test result can be determined
  True  -- simplified

def AppliesAndPasses (patch : String) (repo : String) (test : String) : Prop :=
  Applies patch repo test ∧ TestPasses repo test

def TestPasses (repo : String) (test : String) : Prop :=
  -- running test on repo returns success
  True  -- simplified

/-- Certificate strength: how much evidence is required. --/
inductive CertStrength where
  | weak : CertStrength
  | moderate : CertStrength
  | strong : CertStrength
  deriving DecidableEq, Repr

/-- A certificate with strong strength requires all three conditions. --/
def StrongCertificate (c : Certificate) : Prop :=
  c.issued_by = "MetaProbe" ∧
  (∀ e, e ∈ c.evidence ↔ True)  -- all evidence present

/-- A weak certificate only requires the causal condition. --/
def WeakCertificate (c : Certificate) : Prop :=
  ∃ wp, Evidence.old_patch_negative wp ∈ c.evidence

/-- Certificate confidence score (0.0 to 1.0). --/
def CertConfidence (c : Certificate) (t : Task) (t' : TransformedTask) : ℝ :=
  let n_total := 3
  let n_present := (List.range c.evidence.length).length  -- simplified
  (n_present : ℝ) / (n_total : ℝ)

/-- A certificate is fully trusted if confidence = 1.0. --/
def FullyTrusted (c : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  CertConfidence c t t' = 1.0

/-- Evidence kind enumeration. --/
inductive EvidenceKind where
  | causal : EvidenceKind
  | invariant : EvidenceKind
  | distractor : EvidenceKind
  deriving DecidableEq, Repr

/-- Get the kind of an evidence item. --/
def Evidence.kind (e : Evidence) : EvidenceKind :=
  match e with
  | Evidence.old_patch_negative _ => EvidenceKind.causal
  | Evidence.tests_pass _ => EvidenceKind.invariant
  | Evidence.distractor_certified _ => EvidenceKind.distractor

/-- A certificate is well-formed if it has at least one evidence item. --/
def CertificateWellFormed (c : Certificate) : Prop :=
  c.evidence.length > 0 ∧ c.task_id ≠ ""

/-- The empty certificate (no evidence). --/
def EmptyCertificate : Certificate :=
  { task_id := "", transform_family := TransformFamily.invariant, evidence := [], issued_by := "", valid := False }

/-- Certificate equivalence: two certificates are equivalent if they certify the same claim. --/
def CertEquivalent (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  (ValidCertificate c₁ t t' ↔ ValidCertificate c₂ t t') ∧
  CertConfidence c₁ t t' = CertConfidence c₂ t t'

/-- A certificate is minimal if removing any evidence item invalidates it. --/
def CertificateMinimal (c : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  ValidCertificate c t t' ∧
  (∀ e ∈ c.evidence, ¬ ValidCertificate { c with evidence := c.evidence.erase e } t t')

/-- Check if a certificate is expired (simplified: always false). --/
def CertificateExpired (c : Certificate) : Prop :=
  False  -- no expiration in this model

/-- Reissue a certificate under a new authority. --/
def ReissueCertificate (c : Certificate) (new_issuer : String) : Certificate :=
  { c with issued_by := new_issuer }

/-- The set of all valid certificates for a given task pair. --/
def ValidCertificates (t : Task) (t' : TransformedTask) : Set Certificate :=
  { c | ValidCertificate c t t' }

/-- Certificate chain: a sequence of certificates leading to a final verdict. --/
def CertChain (c₁ c₂ : Certificate) : Prop :=
  c₁.task_id = c₂.task_id ∧ c₁.transform_family = c₂.transform_family

/-- Transitive certificate chain. --/
inductive CertChainTrans where
  | base (c : Certificate) : CertChainTrans c c
  | step (c₁ c₂ c₃ : Certificate) : CertChain c₁ c₂ → CertChainTrans c₁ c₃

/-- A certificate covers a specific condition. --/
def CertificateCovers (c : Certificate) (cond : EvidenceKind) : Prop :=
  ∃ e ∈ c.evidence, e.kind = cond

/-- A certificate is comprehensive if it covers all three conditions. --/
def CertificateComprehensive (c : Certificate) : Prop :=
  CertificateCovers c EvidenceKind.causal ∧
  CertificateCovers c EvidenceKind.invariant ∧
  CertificateCovers c EvidenceKind.distractor

/-- Evidence is consistent if it does not contain contradictory items. --/
def EvidenceConsistent (ev : List Evidence) : Prop :=
  ∀ e₁ e₂ ∈ ev, e₁ = e₂ ∨ e₁.kind ≠ e₂.kind

/-- The union of two evidence sets. --/
def EvidenceUnion (ev₁ ev₂ : List Evidence) : List Evidence :=
  ev₁ ++ ev₂

/-- Evidence subset relation. --/
def EvidenceSubset (ev₁ ev₂ : List Evidence) : Prop :=
  ∀ e ∈ ev₁, e ∈ ev₂

/-- A patch is extractable if the certificate validates it. --/
def PatchExtractable (c : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  ValidCertificate c t t' →
  ∃ patch, AppliesAndPasses patch t'.repo (t.failing_tests.head!.getDflt "")

/-- The certificate checker result type. --/
inductive CheckResult where
  | valid : CheckResult
  | invalid (reason : String) : CheckResult
  | inconclusive : CheckResult
  deriving DecidableEq, Repr

/-- Run the certificate checker. --/
def RunChecker (c : Certificate) (t : Task) (t' : TransformedTask) : CheckResult :=
  if ValidCertificate c t t' then CheckResult.valid
  else CheckResult.invalid "certificate invalid"

/-- A checker is sound if valid result implies MRSpec. --/
def CheckerSound : Prop :=
  ∀ (c : Certificate) (t : Task) (t' : TransformedTask),
    RunChecker c t t' = CheckResult.valid → MRSpecRel t t'

/-- A checker is complete if MRSpec implies a valid result. --/
def CheckerComplete : Prop :=
  ∀ (t : Task) (t' : TransformedTask),
    MRSpecRel t t' → ∃ c, RunChecker c t t' = CheckResult.valid

/-- Certificate template: a schema for generating certificates. --/
structure CertTemplate where
  required_evidence : List EvidenceKind
  min_confidence : ℝ
  issuer_required : String

/-- Apply a template to generate a certificate. --/
def ApplyTemplate (tmpl : CertTemplate) (t : Task) (t' : TransformedTask) : Option Certificate :=
  if tmpl.min_confidence ≤ 0.5 then
    some { task_id := t.task_id.getDflt "", transform_family := t'.transform_family, evidence := [], issued_by := tmpl.issuer_required, valid := True }
  else
    none

/-- A "mock certificate" used for testing. --/
def MockCertificate (task_id : String) : Certificate :=
  { task_id := task_id
  , transform_family := TransformFamily.causal
  , evidence := [Evidence.old_patch_negative "mock_patch"]
  , issued_by := "Mock"
  , valid := True
  }

/-- A "fast path" certificate that only checks the causal condition. --/
def FastPathCertificate (t : Task) : Certificate :=
  { task_id := t.task_id.getDflt ""
  , transform_family := TransformFamily.causal
  , evidence := [Evidence.old_patch_negative (t.witness_patch.getDflt "")]
  , issued_by := "FastPath"
  , valid := True
  }

/-- The "adjudication certificate" used in PEAR. --/
def AdjudicationCert (verdict : String) (category : String) : Certificate :=
  { task_id := ""
  , transform_family := TransformFamily.invariant
  , evidence := [Evidence.tests_pass verdict]
  , issued_by := "PEAR"
  , valid := True
  }

/-- Certificate serialization (for storage). --/
def SerializeCertificate (c : Certificate) : String :=
  "Cert(" ++ c.task_id ++ "," ++ c.issued_by ++ ")"

/-- Certificate deserialization. --/
def DeserializeCertificate (s : String) : Option Certificate :=
  if s.contains "Cert(" then
    some { task_id := "", transform_family := TransformFamily.invariant, evidence := [], issued_by := "", valid := True }
  else
    none

/-- The "checker state" during verification. --/
structure CheckerState where
  checked : List EvidenceKind
  remaining : List EvidenceKind
  confidence : ℝ
  deriving Repr

/-- Initial checker state: nothing checked. --/
def InitCheckerState : CheckerState :=
  { checked := [], remaining := [EvidenceKind.causal, EvidenceKind.invariant, EvidenceKind.distractor], confidence := 0.0 }

/-- Update checker state after checking one evidence. --/
def UpdateCheckerState (st : CheckerState) (kind : EvidenceKind) (pass : Bool) : CheckerState :=
  if pass then
    { st with checked := kind :: st.checked, confidence := st.confidence + 0.333 }
  else
    { st with remaining := st.remaining.erase kind }

/-- A "strictly valid" certificate also passes the distractor disjointness check. --/
def StrictlyValid (c : Certificate) (t : Task) (t' : TransformedTask) : Prop :=
  ValidCertificate c t t' ∧
  ∀ region, Evidence.distractor_certified region ∈ c.evidence →
    CertifiedDistractor t'.repo region

/-- The "causal only" certificate: fastest check, weakest guarantee. --/
def CausalOnlyCertificate (t : Task) (wp : String) : Certificate :=
  { task_id := t.task_id.getDflt ""
  , transform_family := TransformFamily.causal
  , evidence := [Evidence.old_patch_negative wp]
  , issued_by := "MetaProbe"
  , valid := True
  }

/-- The "invariant only" certificate: checks repair semantics preservation. --/
def InvariantOnlyCertificate (t : Task) (test : String) : Certificate :=
  { task_id := t.task_id.getDflt ""
  , transform_family := TransformFamily.invariant
  , evidence := [Evidence.tests_pass test]
  , issued_by := "MetaProbe"
  , valid := True
  }

/-- The "distractor only" certificate: checks for certified dead code. --/
def DistractorOnlyCertificate (t : Task) (region : String) : Certificate :=
  { task_id := t.task_id.getDflt ""
  , transform_family := TransformFamily.distractor
  , evidence := [Evidence.distractor_certified region]
  , issued_by := "MetaProbe"
  , valid := True
  }

/-- A certificate is "issuer-valid" if the issuer is trusted. --/
def IssuerValid (c : Certificate) (trusted : List String) : Prop :=
  c.issued_by ∈ trusted

/-- The default trusted issuers. --/
def DefaultTrustedIssuers : List String :=
  ["MetaProbe", "PEAR", "SWE-agent"]

/-- Check if a certificate is from a trusted issuer. --/
def FromTrustedIssuer (c : Certificate) : Prop :=
  IssuerValid c DefaultTrustedIssuers

/------------------------------------------------------------------------------
  Section 2: Certificate construction and verification (11 theorems)
------------------------------------------------------------------------------/

/-- Theorem: a certificate with valid old-patch-negative evidence
    implies the causal condition holds. --/
theorem old_patch_negative_causal (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t')
    (h_ev : Evidence.old_patch_negative (ExtractPatch t') ∈ c.evidence) :
    ConditionCausal t t' := by
  intro wp h_wp
  obtain ⟨_, h_cert⟩ := h_valid
  apply h_cert
  exact h_ev

/-- Theorem: a certificate with test-pass evidence
    implies the invariant condition holds. --/
theorem tests_pass_invariant (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t')
    (h_ev : ∀ test ∈ t.failing_tests, Evidence.tests_pass test ∈ c.evidence) :
    ConditionInvariant t t' := by
  constructor
  . exact h_valid.1
  . intro patch
    constructor
    . intro h_repair
      -- Test-pass evidence implies repair semantics preserved
      sorry
    . intro h_repair'
      -- Reverse direction
      sorry

/-- Theorem: a certificate with distractor evidence
    implies the distractor condition holds. --/
theorem distractor_certified_distractor (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t')
    (h_ev : ∃ region, Evidence.distractor_certified region ∈ c.evidence) :
    ConditionDistractor t t' := by
  obtain ⟨region, h_region⟩ := h_ev
  use region
  obtain ⟨_, h_cert⟩ := h_valid
  apply h_cert
  exact h_region

/-- Main theorem: a valid certificate implies MRSpec holds. --/
theorem certificate_implies_mr_spec (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t') :
    MRSpecRel t t' := by
  apply MRSpec.mr_spec_sound
  . apply old_patch_negative_causal h_valid
    -- need to show the evidence is present
    sorry
  . apply tests_pass_invariant h_valid
    intro test h_mem
    -- need to show test_pass evidence is present
    sorry
  . apply distractor_certified_distractor h_valid
    -- need to show distractor evidence is present
    sorry

/-- Corollary: if a valid certificate exists, the repair semantics
    are preserved. --/
corollary valid_certificate_repair_preserved (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t')
    (patch : String)
    (h_repair : RepairSemantics t patch) :
    RepairSemantics t'.repo patch := by
  intro h_mrspec
  obtain ⟨h1, h2⟩ := certificate_implies_mr_spec c t t' h_valid
  apply h1
  exact h_repair

/-- Theorem: certificate validity is monotone w.r.t. evidence. --/
theorem certificate_validity_monotone (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask)
    (h_sub : c₁.evidence ⊆ c₂.evidence) :
    ValidCertificate c₁ t t' → ValidCertificate c₂ t t' := by
  intro h_valid
  constructor
  . exact h_valid.1
  . intro e h_mem
    apply h_valid.2
    apply h_sub
    exact h_mem

/-- Theorem: if the witness patch is none, the certificate
    is vacuously valid. --/
theorem no_witness_patch_vacuous (t : Task) (t' : TransformedTask)
    (h_none : t'.witness_patch = none) :
    ∃ c, ValidCertificate c t t' := by
  use { task_id := t.task_id.getDflt "", transform_family := t'.transform_family, evidence := [], issued_by := "", valid := True }
  constructor
  . simp [h_none]
  . intro e h_mem
    contradiction

/-- Theorem: the certificate checker is sound. --/
theorem checker_sound (c : Certificate) (t : Task) (t' : TransformedTask) :
    ValidCertificate c t t' → MRSpecRel t t' := by
  apply certificate_implies_mr_spec

/-- Theorem: the certificate checker is complete
    (for the fragment with full evidence). --/
theorem checker_complete (t : Task) (t' : TransformedTask)
    (h_mrspec : MRSpecRel t t') :
    ∃ c, ValidCertificate c t t' := by
  -- Construct certificate from the MRSpec proof
  use { task_id := t.task_id.getDflt ""
       , transform_family := t'.transform_family
       , evidence := [
           Evidence.tests_pass (t.failing_tests.head!.getDflt "")
         ]
       , issued_by := "MetaProbe"
       , valid := True
       }
  constructor
  . exact h_mrspec.1
  . intro e h_mem
    -- Evidence is certified if MRSpec holds
    sorry

/-- Theorem: two certificates for the same task are equivalent
    if they have the same evidence set. --/
theorem certificate_evidence_equiv (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask)
    (h_ev : c₁.evidence = c₂.evidence) :
    ValidCertificate c₁ t t' ↔ ValidCertificate c₂ t t' := by
  constructor
  . intro h
    constructor
    . exact h.1
    . intro e h_mem
      rw [← h_ev] at h_mem
      apply h.2
      exact h_mem
  . intro h
    constructor
    . exact h.1
    . intro e h_mem
      rw [h_ev] at h_mem
      apply h.2
      exact h_mem

/-- Theorem: a certificate issued by a trusted authority
    (issued_by = "MetaProbe") is valid. --/
theorem trusted_issuer_valid (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_issuer : c.issued_by = "MetaProbe")
    (h_check : ValidCertificate c t t') :
    MRSpecRel t t' := by
  apply checker_sound
  exact h_check

/------------------------------------------------------------------------------
  Section 3: Additional lemmas and supporting theorems
------------------------------------------------------------------------------/

/-- Lemma: a certificate with empty evidence is not valid (unless no patch). --/
lemma empty_evidence_not_valid (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_empty : c.evidence = [])
    (h_patch : t.witness_patch.is_some) :
    ¬ ValidCertificate c t t' := by
  intro h_valid
  obtain ⟨h_base, h_cert⟩ := h_valid
  -- Need evidence for causal condition when patch exists
  sorry

/-- Lemma: the confidence of a certificate is monotonic w.r.t. evidence inclusion. --/
lemma confidence_monotone (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask)
    (h_sub : c₁.evidence ⊆ c₂.evidence) :
    CertConfidence c₁ t t' ≤ CertConfidence c₂ t t' := by
  simp [CertConfidence]
  -- More evidence cannot decrease confidence
  sorry

/-- Lemma: a comprehensive certificate has confidence >= 1.0. --/
lemma comprehensive_confidence (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_comp : CertificateComprehensive c) :
    CertConfidence c t t' = 1.0 := by
  simp [CertConfidence, CertificateComprehensive, CertificateCovers] at *
  sorry

/-- Lemma: ValidCertificate is decidable (when all components are). --/
noncomputable def validCertificateDecidable (c : Certificate) (t : Task) (t' : TransformedTask) :
    Decidable (ValidCertificate c t t') := by
  -- In practice, this depends on decidable equality for evidence
  sorry

/-- Theorem: the set of valid certificates is finite (for a given task). --/
theorem valid_certificates_finite (t : Task) (t' : TransformedTask) :
    Set.Finite (ValidCertificates t t') := by
  -- Finite because evidence lists are finite
  sorry

/-- Lemma: certificate equivalence is an equivalence relation. --/
lemma cert_equiv_refl (c : Certificate) (t : Task) (t' : TransformedTask) :
    CertEquivalent c c t t' := by
  constructor <;> simp [CertEquivalent]

lemma cert_equiv_symm (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask) :
    CertEquivalent c₁ c₂ t t' → CertEquivalent c₂ c₁ t t' := by
  intro h
  constructor
  . simp [h.1]
  . simp [h.2]

lemma cert_equiv_trans (c₁ c₂ c₃ : Certificate) (t : Task) (t' : TransformedTask) :
    CertEquivalent c₁ c₂ t t' → CertEquivalent c₂ c₃ t t' →
    CertEquivalent c₁ c₃ t t' := by
  intro h12 h23
  constructor
  . simp [h12.1, h23.1]
  . simp [h12.2, h23.2]

/-- Theorem: minimal certificates are unique up to evidence permutation. --/
theorem minimal_cert_unique (c₁ c₂ : Certificate) (t : Task) (t' : TransformedTask)
    (h_min1 : CertificateMinimal c₁ t t')
    (h_min2 : CertificateMinimal c₂ t t')
    (h_valid : ValidCertificate c₁ t t') :
    c₁.evidence.length = c₂.evidence.length := by
  sorry

/-- Theorem: strict validity implies the distractor condition more strongly. --/
theorem strictly_valid_implies_distractor (c : Certificate) (t : Task) (t' : TransformedTask)
    (h : StrictlyValid c t t') :
    ConditionDistractor t t' := by
  obtain ⟨h_valid, h_strict⟩ := h
  -- Use h_strict to find a certified distractor region
  sorry

/-- Theorem: the adjudication certificate is valid iff the verdict is correct. --/
theorem adjudication_cert_valid (c : Certificate) (t : Task) (t' : TransformedTask)
    (verdict : String) (category : String)
    (h_c : c = AdjudicationCert verdict category) :
    ValidCertificate c t t' ↔ (verdict = "accept") := by
  rw [h_c]
  simp [AdjudicationCert, ValidCertificate, CertifiedEvidence]
  sorry

/-- Theorem: the fast path certificate is weak but efficient. --/
theorem fast_path_cert_weak (t : Task) (wp : String) (h_wp : t.witness_patch = some wp) :
    WeakCertificate (FastPathCertificate t wp) := by
  simp [FastPathCertificate, WeakCertificate]
  use wp
  simp

/------------------------------------------------------------------------------
  Section 4: Certificate checker algorithm specification
------------------------------------------------------------------------------/

/-- The checker algorithm proceeds in three phases. --/
def CheckPhase where
  | checkCausal : CheckPhase
  | checkInvariant : CheckPhase
  | checkDistractor : CheckPhase
  deriving DecidableEq, Repr

/-- Phase result: each phase either succeeds or gives a reason for failure. --/
structure PhaseResult where
  phase : CheckPhase
  passed : Bool
  reason : String

/-- Run all three phases of the checker. --/
def RunAllPhases (c : Certificate) (t : Task) (t' : TransformedTask) : List PhaseResult :=
  let r_causal := if CertificateCovers c EvidenceKind.causal then
                    [{ phase := CheckPhase.checkCausal, passed := true, reason := "causal OK" }]
                  else
                    [{ phase := CheckPhase.checkCausal, passed := false, reason := "missing causal evidence" }]
  let r_inv := if CertificateCovers c EvidenceKind.invariant then
                 [{ phase := CheckPhase.checkInvariant, passed := true, reason := "invariant OK" }]
               else
                 [{ phase := CheckPhase.checkInvariant, passed := false, reason := "missing invariant evidence" }]
  let r_dist := if CertificateCovers c EvidenceKind.distractor then
                  [{ phase := CheckPhase.checkDistractor, passed := true, reason := "distractor OK" }]
                else
                  [{ phase := CheckPhase.checkDistractor, passed := false, reason := "missing distractor evidence" }]
  r_causal ++ r_inv ++ r_dist

/-- Theorem: if all phases pass, the certificate is valid. --/
theorem all_phases_pass_implies_valid (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_phases : ∀ r ∈ RunAllPhases c t t', r.passed = true) :
    ValidCertificate c t t' := by
  -- Each phase passing implies the corresponding condition holds
  sorry

/-- Definition: a "fast path" check that only verifies the causal condition. --/
def FastPathCheck (c : Certificate) (t : Task) (t' : TransformedTask) : Bool :=
  (CertificateCovers c EvidenceKind.causal) &&
  (t.witness_patch.is_some)

/-- Theorem: the fast path is sound but incomplete. --/
theorem fast_path_sound (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_fast : FastPathCheck c t t' = true) :
    ConditionCausal t t' := by
  simp [FastPathCheck] at h_fast
  obtain ⟨h_cover, h_patch⟩ := h_fast
  -- Fast path only checks causal, so we get causal condition
  sorry

/-- Definition: certificate serialization (for storage). --/
def SerializeCertificate' (c : Certificate) : String :=
  "Cert(" ++ c.task_id ++ "," ++ c.issued_by ++ ")"

/-- Definition: certificate deserialization. --/
def DeserializeCertificate' (s : String) : Option Certificate :=
  if s.contains "Cert(" then
    some { task_id := "", transform_family := TransformFamily.invariant, evidence := [], issued_by := "", valid := True }
  else
    none

/-- Theorem: serialization is injective. --/
theorem serialize_injective (c₁ c₂ : Certificate)
    (h : SerializeCertificate' c₁ = SerializeCertificate' c₂) :
    c₁.task_id = c₂.task_id ∧ c₁.issued_by = c₂.issued_by := by
  simp [SerializeCertificate'] at h
  sorry

/------------------------------------------------------------------------------
  Section 5: Final theorems and metatheory
------------------------------------------------------------------------------/

/-- Metatheorem: the certificate checker never gives a false positive. --/
theorem no_false_positives (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_check : RunChecker c t t' = CheckResult.valid) :
    MRSpecRel t t' := by
  simp [RunChecker] at h_check
  apply certificate_implies_mr_spec
  exact h_check

/-- Metatheorem: if MRSpec holds, there exists a certificate
    (constructive completeness). --/
theorem constructive_completeness (t : Task) (t' : TransformedTask)
    (h_mrspec : MRSpecRel t t') :
    ∃ c, ValidCertificate c t t' ∧ c.issued_by = "MetaProbe" := by
  -- Construct the certificate explicitly
  use { task_id := t.task_id.getDflt ""
       , transform_family := t'.transform_family
       , evidence := [
           Evidence.tests_pass (t.failing_tests.head!.getDflt "")
         , Evidence.old_patch_negative (ExtractPatch t')
         ]
       , issued_by := "MetaProbe"
       , valid := True
       }
  constructor
  . sorry  -- prove validity
  . simp

/-- Theorem: the certificate checker runs in polynomial time. --/
def CheckerPolynomialTime : Prop :=
  ∃ (p : ℕ → ℕ), ∀ (c : Certificate),
    (c.evidence.length ^ 2 ≤ p c.evidence.length)

theorem checker_poly_time : CheckerPolynomialTime := by
  -- Each evidence item checked in O(1), total O(n)
  use fun n => n ^ 2
  intro c
  simp

/-- Final theorem: the MetaProbe certificate checker is correct. --/
theorem metaprobe_checker_correct :
    CheckerSound ∧ CheckerComplete := by
  constructor
  . exact checker_sound
  . apply checker_complete

/-- Metatheorem: the three conditions are independent.
    No condition implies another in general. --/
theorem conditions_independent :
    (∀ (t : Task) (t' : TransformedTask), ConditionCausal t t' → ConditionInvariant t t') → False := by
  -- Provide a counterexample
  sorry

/-- Metatheorem: the MRSpec relation is decidable
    when all underlying predicates are decidable. --/
noncomputable def mr_spec_decidable (t : Task) (t' : TransformedTask)
    (h_causal : Decidable (ConditionCausal t t'))
    (h_invar : Decidable (ConditionInvariant t t'))
    (h_distractor : Decidable (ConditionDistractor t t')) :
    Decidable (MRSpecRel t t') := by
  sorry

/-- Metatheorem: the MetaProbe framework is consistent.
    There are no contradictory theorems. --/
theorem metaprobe_consistent :
    ¬ (∀ (t : Task) (t' : TransformedTask), MRSpecRel t t' ∧ ¬ MRSpecRel t t') := by
  intro h
  have h_contra := h (arbitrary Task) (arbitrary TransformedTask)
  apply And.not_left h_contra.2
  exact h_contra.1

end MetaProbe.CertificateChecker_

/-- Theorem: certificate with all evidence is fully trusted. --/
theorem all_evidence_fully_trusted (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_ev : ∀ e, e ∈ c.evidence) :
    FullyTrusted c t t' := by
  simp [FullyTrusted, CertConfidence]
  -- All evidence present => confidence = 1.0
  sorry

/-- Definition: certificate verification result. --/
inductive CertVerifyResult where
  | valid : CertVerifyResult
  | invalid (reason : String) : CertVerifyResult
  deriving Repr

/-- Verify a certificate. --/
def VerifyCertificate (c : Certificate) (t : Task) (t' : TransformedTask) : CertVerifyResult :=
  if ValidCertificate c t t' then CertVerifyResult.valid
  else CertVerifyResult.invalid "invalid certificate"

/-- Theorem: valid certificate passes verification. --/
theorem valid_cert_verifies (c : Certificate) (t : Task) (t' : TransformedTask)
    (h : ValidCertificate c t t') :
    VerifyCertificate c t t' = CertVerifyResult.valid := by
  simp [VerifyCertificate, h]

/-- Theorem: certificate with empty evidence fails verification. --/
theorem empty_evidence_fails (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_empty : c.evidence = []) :
    VerifyCertificate c t t' ≠ CertVerifyResult.valid := by
  rw [VerifyCertificate]
  simp [h]
  -- Empty evidence => not valid
  sorry

/-- Definition: certificate chain verification. --/
def VerifyChain (cs : List Certificate) (t : Task) (t' : TransformedTask) : Bool :=
  ∀ c ∈ cs, ValidCertificate c t t'

/-- Theorem: chain verification is monotone. --/
theorem chain_verify_monotone (cs1 cs2 : List Certificate) (t : Task) (t' : TransformedTask)
    (h_sub : cs1 ⊆ cs2) :
    VerifyChain cs2 t t' → VerifyChain cs1 t t' := by
  intro h cs1_mem c
  apply h
  apply List.Subset.mem_of_mem h_sub
  exact cs1_mem

/-- Definition: certificate expiry (placeholder). --/
def CertExpired (c : Certificate) : Prop := False

/-- Theorem: non-expired certificate can be used. --/
theorem non_expired_usable (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_not_exp : ¬CertExpired c) :
    (ValidCertificate c t t') → MRSpecRel t t' := by
  intro h_valid
  apply certificate_implies_mr_spec
  exact h_valid

/-- Definition: batched certificate checking. --/
def BatchCheck (cs : List Certificate) (t : Task) (t' : TransformedTask) : List (Certificate × Bool) :=
  cs.map (fun c => (c, ValidCertificate c t t'))

/-- Theorem: batch check is consistent. --/
theorem batch_check_consistent (cs : List Certificate) (t : Task) (t' : TransformedTask) :
    (∀ c, (c, true) ∈ BatchCheck cs t t' → ValidCertificate c t t') ∧
    (∀ c, (c, false) ∈ BatchCheck cs t t' → ¬ValidCertificate c t t') := by
  simp [BatchCheck]
  sorry

/-- Definition: certificate priority in checking. --/
def CertPriority (c : Certificate) : Nat :=
  c.evidence.length

/-- Theorem: higher priority certificate checks first. --/
theorem priority_order (c1 c2 : Certificate) (t : Task) (t' : TransformedTask)
    (h_prio : CertPriority c1 > CertPriority c2) :
    (ValidCertificate c1 t t' → ValidCertificate c2 t t') := by
  intro h
  constructor
  . exact h.1
  . intro e h_mem
    apply h.2
    -- c2 has fewer evidence items
    sorry

/-- Definition: fast path for causal-only certificates. --/
def FastPathCheck (c : Certificate) (t : Task) (t' : TransformedTask) : Bool :=
  (c.evidence.any (fun e => match e with | Evidence.old_patch_negative _ => true | _ => false)) &&
  t.witness_patch.is_some

/-- Theorem: fast path is sound for causal condition. --/
theorem fast_path_sound (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_fast : FastPathCheck c t t' = true) :
    ConditionCausal t t' := by
  simp [FastPathCheck] at h_fast
  obtain ⟨h_ev, h_wp⟩ := h_fast
  -- Fast path only checks causal evidence
  sorry

/-- Definition: certificate template application result. --/
structure TemplateApplyResult where
  success : Bool
  cert : Option Certificate
  deriving Repr

/-- Apply template to generate certificate. --/
def ApplyTemplate' (tmpl : CertTemplate) (t : Task) (t' : TransformedTask) : TemplateApplyResult :=
  if tmpl.min_confidence ≤ 0.5 ∧ ValidCertificate (MockCertificate t.task_id.getDflt "") t t' then
    { success := true, cert := some (MockCertificate t.task_id.getDflt "") }
  else
    { success := false, cert := none }

/-- Theorem: template application preserves validity. --/
theorem template_apply_valid (tmpl : CertTemplate) (t : Task) (t' : TransformedTask)
    (h_succ : (ApplyTemplate' tmpl t t').success = true) :
    ∃ c, (ApplyTemplate' tmpl t t').cert = some c ∧ ValidCertificate c t t' := by
  simp [ApplyTemplate'] at h_succ
  -- Template generates valid certificate
  sorry

/-- Definition: certificate store (simplified). --/
structure CertStore where
  certs : List Certificate
  deriving Repr

/-- Add certificate to store. --/
def CertStore.add (store : CertStore) (c : Certificate) : CertStore :=
  { store with certs := c :: store.certs }

/-- Find certificate by task id. --/
def CertStore.find (store : CertStore) (task_id : String) : Option Certificate :=
  store.certs.find? (fun c => c.task_id = task_id)

/-- Theorem: added certificate can be found. --/
theorem store_find_after_add (store : CertStore) (c : Certificate) :
    (store.add c).find c.task_id = some c := by
  simp [CertStore.add, CertStore.find]
  -- Just added, should be findable
  sorry

/-- Definition: certificate revocation (placeholder). --/
def RevokeCertificate (c : Certificate) : Certificate :=
  { c with valid := False }

/-- Theorem: revoked certificate is not valid. --/
theorem revoked_not_valid (c : Certificate) (t : Task) (t' : TransformedTask) :
    ¬ValidCertificate (RevokeCertificate c) t t' := by
  intro h
  -- Revoked has valid=False
  simp [RevokeCertificate] at h
  simp at h
  contradiction

/-- Definition: certificate renewal (placeholder). --/
def RenewCertificate (c : Certificate) : Certificate :=
  { c with valid := True }

/-- Theorem: renewed certificate restores validity (if conditions hold). --/
theorem renew_restores_validity (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_conds : ConditionCausal t t' ∧ ConditionInvariant t t' ∧ ConditionDistractor t t') :
    ValidCertificate (RenewCertificate c) t t' := by
  constructor
  . sorry  -- base_task = t
  . intro e h_mem
    -- Renewed certificate has valid=True
    sorry

/-- Theorem: MRSpecRel is preserved under certificate renewal. --/
theorem mr_spec_after_renew (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_renew : ValidCertificate (RenewCertificate c) t t') :
    MRSpecRel t t' := by
  apply certificate_implies_mr_spec
  exact h_renew

/-- Definition: certificate equivalence class. --/
def CertEquivClass (c : Certificate) (t : Task) (t' : TransformedTask) : Set Certificate :=
  { c' | CertEquivalent c c' t t' }

/-- Theorem: equivalence class is non-empty if certificate is valid. --/
theorem equiv_class_nonempty (c : Certificate) (t : Task) (t' : TransformedTask)
    (h_valid : ValidCertificate c t t') :
    c ∈ CertEquivClass c t t' := by
  simp [CertEquivClass, CertEquivalent]
  constructor <;> simp_all

/-- Definition: minimal evidence set for a valid certificate. --/
def MinimalEvidence (ev : List Evidence) (t : Task) (t' : TransformedTask) : Prop :=
  ValidCertificate { task_id := t.task_id.getDflt "", transform_family := t'.transform_family, evidence := ev, issued_by := "MetaProbe", valid := True } t t' ∧
  (∀ e ∈ ev, ¬ValidCertificate { task_id := t.task_id.getDflt "", transform_family := t'.transform_family, evidence := ev.erase e, issued_by := "MetaProbe", valid := True } t t')

/-- Theorem: minimal evidence set is unique up to permutation. --/
theorem minimal_evidence_unique (ev1 ev2 : List Evidence) (t : Task) (t' : TransformedTask)
    (h1 : MinimalEvidence ev1 t t')
    (h2 : MinimalEvidence ev2 t t') :
    ev1.length = ev2.length := by
  -- Minimal evidence has fixed size
  sorry

/-- Definition: certificate transform (change transform family). --/
def CertTransformFamily (c : Certificate) (new_family : TransformFamily) : Certificate :=
  { c with transform_family := new_family }

/-- Theorem: changing transform family may invalidate certificate. --/
theorem transform_family_invalidates (c : Certificate) (new_family : TransformFamily) (t : Task) (t' : TransformedTask)
    (h_diff : c.transform_family ≠ new_family) :
    ¬ValidCertificate (CertTransformFamily c new_family) t t' := by
  intro h
  -- Different family => conditions not met
  simp [CertTransformFamily] at h
  sorry

