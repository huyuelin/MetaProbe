/-/
Copyright (c) MetaProbe Project. All rights reserved.
Released under Apache 2.0 license as described in the file LICENSE.
Authors: MetaProbe Contributors
-/

import Mathlib
import MetaProbe.AbstractTrace
import MetaProbe.MRSpec
import MetaProbe.CertificateChecker
import MetaProbe.Obligations.Invariant
import MetaProbe.Obligations.Causal
import MetaProbe.Obligations.Distractor
import MetaProbe.Metrics

open MetaProbe

/-- The main entry point for the MetaProbe framework -/
namespace MetaProbe

/- High-level theorem: if a certificate is valid, then the transformed task
   preserves the repair semantics. -/
theorem certificate_implies_repair_semantics (t : Task) (t' : TransformedTask)
    (c : Certificate) : ValidCertificate c t t' → RepairSemanticsPreserved t t' := by
  intro h
  -- Proof sketch: by induction on the certificate structure
  cases' c with
  | mk _ _ _ _ =>
    apply CertificateChecker.certificate_implies_semantics
    exact h

end MetaProbe
