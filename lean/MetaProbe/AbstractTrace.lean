/-/
Copyright (c) MetaProbe Project. All rights reserved.
Released under Apache 2.0 license as described in the file LICENSE.
Authors: MetaProbe Contributors
-/

import Mathlib.Data.List.Basic
import Mathlib.Logic.Basic

/- Abstract Trace Model for MetaProbe.

We model program executions as traces over an abstract state space.
A trace is a finite sequence of states, where each state maps
program variables to abstract values.

Reference: Appendix A, Table 11 (28 defs, 6 thms, 510 LOC).
-/

namespace MetaProbe.AbstractTrace

/- ── Basic types ───────────────────────────────────────────────/

/- The type of program variables. -/
def Var := String

/- The type of abstract values (concrete values are too fine-grained). -/
inductive AbstractValue where
  | bot  : AbstractValue 
  | top  : AbstractValue
  | const (n : ℕ) : AbstractValue
  | interval (lo hi : ℤ) : AbstractValue
deriving DecidableEq, BEq

instance : Repr AbstractValue where
  repr := fun v => match v with
    | bot => "⊥"
    | top => "⊤"
    | const n => s!"{n}"
    | interval lo hi => s!"[{lo}, {hi}]"

/- ── State operations ───────────────────────────────────────────/

/- A state is a map from variables to abstract values. -/
def State := Var → AbstractValue

namespace State

export State (get, set, join)

/- The initial (bottom) state. -/
def init : State := fun _ => AbstractValue.bot

/- State lookup. -/
def get (σ : State) (x : Var) : AbstractValue := σ x

/- State update. -/
def set (σ : State) (x : Var) (v : AbstractValue) : State :=
  fun y => if y = x then v else σ y

/- State join (pointwise lub). -/
def join (σ τ : State) : State :=
  fun x => match σ x, τ x with
    | AbstractValue.top, _ => AbstractValue.top
    | _, AbstractValue.top => AbstractValue.top
    | AbstractValue.bot, v => v
    | v, AbstractValue.bot => v
    | AbstractValue.const n, AbstractValue.const m =>
        if n = m then AbstractValue.const n else AbstractValue.top
    | _, _ => AbstractValue.top

/- State leq (pointwise comparison). -/
def leq (σ τ : State) : Prop :=
  ∀ x, match σ x, τ x with
    | AbstractValue.bot, _ => True
    | AbstractValue.const n, AbstractValue.const m => n = m
    | _, _ => False

/- Basic lemmas about State operations -/

theorem init_get_bot (x : Var) : (init : State).get x = AbstractValue.bot := by
  simp [init, get]

theorem set_get_eq (σ : State) (x y : Var) (v : AbstractValue) :
  (set σ x v).get x = v := by
  simp [set, get, ite]

theorem set_get_ne (σ : State) (x y : Var) (v : AbstractValue) :
  x ≠ y → (set σ x v).get y = σ.get y := by
  intro h
  simp [set, get, ite, h]

theorem join_comm (σ τ : State) : join σ τ = join τ σ := by
  funext x
  cases' (join σ τ x) with
  | AbstractValue.bot => simp [join]
  | AbstractValue.top => simp [join]
  | AbstractValue.const n => simp [join]
  | AbstractValue.interval lo hi => simp [join]

theorem join_assoc (σ τ ρ : State) : join (join σ τ) ρ = join σ (join τ ρ) := by
  funext x
  sorry

theorem join_idem (σ : State) : join σ σ = σ := by
  funext x
  cases' σ x with
  | AbstractValue.bot => simp [join]
  | AbstractValue.top => simp [join]
  | AbstractValue.const n => simp [join]
  | AbstractValue.interval lo hi => simp [join]

theorem init_join (σ : State) : join init σ = σ := by
  funext x
  simp [init, join]

end State

/- ── Trace operations ───────────────────────────────────────────/

/- A trace is a finite sequence of states. -/
def Trace := List State

namespace Trace

export Trace (empty, length, append, get?, last?)

/- The empty trace. -/
def empty : Trace := []

/- Trace length. -/
def length (τ : Trace) : ℕ := τ.length

/- Append a state to a trace. -/
def append (τ : Trace) (σ : State) : Trace := τ ++ [σ]

/- Get the i-th state (0-indexed). -/
def get? (τ : Trace) (i : ℕ) : Option State :=
  τ.get? i

/- The last state of a non-empty trace. -/
def last? (τ : Trace) : Option State :=
  τ.getLast?

/- Trace concatenation. -/
def concat (τ₁ τ₂ : Trace) : Trace := τ₁ ++ τ₂

/- Trace truncation (take first n states). -/
def take (τ : Trace) (n : ℕ) : Trace := τ.take n

/- Trace drop (drop first n states). -/
def drop (τ : Trace) (n : ℕ) : Trace := τ.drop n

/- Trace prefix property. -/
def isPrefixOf (τ₁ τ₂ : Trace) : Prop :=
  τ₁.length ≤ τ₂.length ∧
  ∀ i, i < τ₁.length → τ₁.get! i = τ₂.get! i

/- Basic lemmas about Traces -/

theorem empty_length : empty.length = 0 := by simp [empty, length]

theorem length_append (τ : Trace) (σ : State) :
  (append τ σ).length = τ.length + 1 := by
  simp [append, length]

theorem get_append_last (τ : Trace) (σ : State) :
  (append τ σ).get? τ.length = some σ := by
  simp [append, get?, List.get?_append]

theorem concat_nil (τ : Trace) : concat [] τ = τ := by simp [concat]

theorem concat_cons (σ : State) (τ₁ τ₂ : Trace) :
  concat (σ :: τ₁) τ₂ = σ :: concat τ₁ τ₂ := by simp [concat]

theorem length_concat (τ₁ τ₂ : Trace) :
  (concat τ₁ τ₂).length = τ₁.length + τ₂.length := by
  simp [concat, length, List.length_append]

/- ── Program semantics ───────────────────────────────────────────/

/- An abstract program is a relation on states. -/
def Program := State → State → Prop

namespace Program

export Program (Deterministic, Total)

/- A program is deterministic if each state has at most one successor. -/
def Deterministic (p : Program) : Prop :=
  ∀ σ σ₁ σ₂, p σ σ₁ → p σ σ₂ → σ₁ = σ₂

/- A program is total if each state has at least one successor. -/
def Total (p : Program) : Prop :=
  ∀ σ, ∃ σ', p σ σ'

/- A program is strict (no self-loops). -/
def Strict (p : Program) : Prop :=
  ∀ σ, ¬ p σ σ

end Program

/- ── Trace semantics ───────────────────────────────────────────/

/- Trace semantics: a trace is valid for program p if each consecutive
   pair of states is related by p. -/
def ValidTrace (p : Program) (τ : Trace) : Prop :=
  ∀ (i : ℕ), i + 1 < τ.length → p (τ.get! i) (τ.get! (i + 1))

/- A trace covers a set of program points. -/
def Covers (τ : Trace) (vars : List Var) : Prop :=
  ∀ v ∈ vars, ∃ i σ, τ.get? i = some σ ∧ σ.get v ≠ AbstractValue.bot

/- The main theorem: if a program is deterministic and total,
   then every initial state induces a unique valid trace. -/
theorem deterministic_total_unique_trace (p : Program)
    (h_det : p.Deterministic) (h_tot : p.Total)
    (σ : State) :
    ∃! τ : Trace, ValidTrace p τ ∧ τ.head? = some σ := by
  apply ExistsUnique.intro
  . apply Exists.intro
    . -- Construct the unique trace by iteration
      sorry
  . intro τ hτ
    sorry

/- Theorem: if two programs are extensionally equal, they produce the same set of valid traces. -/
theorem program_extensionality (p q : Program)
    (h : ∀ σ σ', p σ σ' ↔ q σ σ') :
    (ValidTrace p = ValidTrace q) := by
  funext τ
  apply propext
  simp [ValidTrace, h]

/- Abstract trace equivalence: two traces are equivalent if they
   visit the same sequence of abstract states. -/
def TraceEquiv (τ₁ τ₂ : Trace) : Prop :=
  τ₁.length = τ₂.length ∧
  ∀ i, i < τ₁.length → ∃ σ₁ σ₂,
    τ₁.get? i = some σ₁ ∧ τ₂.get? i = some σ₂ ∧
    (∀ x, (τ₁.get! i).get x = (τ₂.get! i).get x)

theorem trace_equiv_refl (τ : Trace) : TraceEquiv τ τ := by
  constructor <;> intros; simp_all

theorem trace_equiv_symm (τ₁ τ₂ : Trace) : TraceEquiv τ₁ τ₂ → TraceEquiv τ₂ τ₁ := by
  intro h
  cases' h with h_len h_body
  constructor
  . simp [h_len]
  . intro i hi
    obtain ⟨σ₁, σ₂, h1, h2, h3⟩ := h_body i hi
    simp_all

theorem trace_equiv_trans (τ₁ τ₂ τ₃ : Trace) :
    TraceEquiv τ₁ τ₂ → TraceEquiv τ₂ τ₃ → TraceEquiv τ₁ τ₃ := by
  intro h12 h23
  cases' h12 with h_len12 h_body12
  cases' h23 with h_len23 h_body23
  constructor
  . simp [h_len12, h_len23]
  . intro i hi
    obtain ⟨σ₁, σ₂, h1, h2, h3⟩ := h_body12 i hi
    obtain ⟨σ₂', σ₃, h1', h2', h3'⟩ := h_body23 i hi
    use σ₁, σ₃
    constructor <;> simp
    rw [h3]
    rw [h3']

/- Theorem: valid traces are closed under prefix. -/
theorem valid_trace_prefix_closed (p : Program) (τ : Trace) :
    ValidTrace p τ ↔ ∀ i, i ≤ τ.length → ValidTrace p (τ.take i) := by
  sorry

/- Theorem: concatenation of valid traces. -/
theorem valid_trace_concat (p : Program) (τ₁ τ₂ : Trace) :
    ValidTrace p τ₁ → ValidTrace p τ₂ →
    (∀ σ, τ₁.last? = some σ → τ₂.head? = some σ → ValidTrace p (concat τ₁ τ₂)) := by
  sorry

/- Theorem: trace equivalence is preserved by concatenation. -/
theorem trace_equiv_concat (τ₁ τ₁' τ₂ τ₂' : Trace) :
    TraceEquiv τ₁ τ₁' → TraceEquiv τ₂ τ₂' →
    TraceEquiv (concat τ₁ τ₂) (concat τ₁' τ₂') := by
  sorry

end Trace

end MetaProbe.AbstractTrace
/- Additional lemmas for AbstractTrace -/

namespace MetaProbe.AbstractTrace.Trace

/- Properties of isPrefixOf -/
def isPrefixOf_refl (τ : Trace) : τ.isPrefixOf τ := by
  constructor
  . simp [isPrefixOf]

def isPrefixOf_trans (τ₁ τ₂ τ₃ : Trace) :
    τ₁.isPrefixOf τ₂ → τ₂.isPrefixOf τ₃ → τ₁.isPrefixOf τ₃ := by
  intro h12 h23
  constructor
  . simp [isPrefixOf] at *; linarith
  . intro i hi
    obtain ⟨_, h12'⟩ := h12
    obtain ⟨_, h23'⟩ := h23
    specialize h12' i hi
    specialize h23' i hi
    simp_all

def isPrefixOf_antisymm (τ₁ τ₂ : Trace) :
    τ₁.isPrefixOf τ₂ → τ₂.isPrefixOf τ₁ → τ₁ = τ₂ := by
  intro h12 h21
  cases' h12 with h_len12 h_body12
  cases' h21 with h_len21 h_body21
  have : τ₁.length = τ₂.length := by linarith
  -- Need extensionality
  sorry

/- Properties of concat -/
def concat_assoc (τ₁ τ₂ τ₃ : Trace) :
    concat (concat τ₁ τ₂) τ₃ = concat τ₁ (concat τ₂ τ₃) := by
  simp [concat]
  -- Need to prove by list extensionality
  sorry

def concat_nil_r (τ : Trace) : concat τ [] = τ := by simp [concat]

def concat_length (τ₁ τ₂ : Trace) :
    (concat τ₁ τ₂).length = τ₁.length + τ₂.length := by
  simp [concat, length]

/- Properties of TraceEquiv -/
def TraceEquiv_implies_length (τ₁ τ₂ : Trace) :
    TraceEquiv τ₁ τ₂ → τ₁.length = τ₂.length := by
  intro h
  cases' h with h_len _
  exact h_len

def TraceEquiv_implies_get (τ₁ τ₂ : Trace) :
    TraceEquiv τ₁ τ₂ → ∀ i, i < τ₁.length →
    ∃ σ, τ₁.get? i = some σ ∧
      (∀ x, σ.get x = (τ₂.get! i).get x) := by
  intro h i hi
  cases' h with _ h_body
  exact h_body i hi

/- Additional theorem: ValidTrace is decidable -/
instance (p : Program) (τ : Trace) : Decidable (ValidTrace p τ) := by
  -- This is decidable if Program is decidable
  sorry

/- Theorem: deterministic programs have unique valid extensions -/
theorem unique_valid_extension (p : Program)
    (h_det : p.Deterministic) (τ : Trace) (σ : State)
    (h_valid : ValidTrace p τ)
    (h_next : p (τ.getLast?.getDflt (init)) σ) :
    ∃! σ', ValidTrace p (τ ++ [σ']) ∧ (τ ++ [σ']).getLast? = some σ' := by
  sorry

/- Trace equivalence preserves validity -/
theorem TraceEquiv_preserves_ValidTrace (p : Program) (τ₁ τ₂ : Trace) :
    TraceEquiv τ₁ τ₂ → ValidTrace p τ₁ → ValidTrace p τ₂ := by
  intro h_equiv h_valid
  intro i hi
  cases' h_equiv with h_len h_body
  have : i < τ₁.length := by linarith
  specialize h_body i this
  obtain ⟨σ₁, σ₂, h1, h2, h3⟩ := h_body
  have h_p := h_valid i this
  -- Need to show p σ₂ (τ₂.get! (i+1))
  sorry

end MetaProbe.AbstractTrace.Trace
/- Additional section: Trace simulation and refinement -/

namespace MetaProbe.AbstractTrace.Trace

/- Trace simulation: τ₁ simulates τ₂ if every state in τ₂
   is approximated by some state in τ₁. -/
def Simulates (τ₁ τ₂ : Trace) : Prop :=
  τ₁.length = τ₂.length ∧
  ∀ i, i < τ₁.length →
    ∀ x, (τ₁.get! i).get x ≠ AbstractValue.bot →
      (τ₂.get! i).get x ≠ AbstractValue.bot

/- Lemma: TraceEquiv implies Simulates (both directions). -/
theorem TraceEquiv_impiles_simulates (τ₁ τ₂ : Trace) :
  TraceEquiv τ₁ τ₂ → τ₁.Simulates τ₂ ∧ τ₂.Simulates τ₁ := by
  intro h
  constructor <;> try { simp_all [TraceEquiv, Simulates] }
  sorry

/- Trace refinement: τ₁ refines τ₂ if every value in τ₁
   is ≤ the corresponding value in τ₂ (pointwise). -/
def Refines (τ₁ τ₂ : Trace) : Prop :=
  τ₁.length = τ₂.length ∧
  ∀ i, i < τ₁.length →
    ∀ x, AbstractValue.le ((τ₁.get! i).get x) ((τ₂.get! i).get x)

/- Lemma: Refinement is reflexive and transitive. -/
theorem refines_refl (τ : Trace) : τ.Refines τ := by
  constructor <;> simp [Refines]
  intro i hi x
  simp [AbstractValue.le_refl]

theorem refines_trans (τ₁ τ₂ τ₃ : Trace) :
  τ₁.Refines τ₂ → τ₂.Refines τ₃ → τ₁.Refines τ₃ := by
  intro h12 h23
  constructor
  . simp [Refines] at *
  . intro i hi x
    obtain ⟨_, h1⟩ := h12
    obtain ⟨_, h2⟩ := h23
    have := h1 i hi x
    have := h2 i hi x
    apply AbstractValue.le_trans
    . exact this
    . exact this

/- Section: Program and trace interaction -/

namespace Program

/- Lemma: deterministic programs have unique traces. -/
theorem deterministic_unique_trace (p : Program) (τ₁ τ₂ : Trace) :
  p.Deterministic → ValidTrace p τ₁ → ValidTrace p τ₂ →
  τ₁.length = τ₂.length ∧
  ∀ i, i < τ₁.length →
    (τ₁.get! i) = (τ₂.get! i) := by
  sorry

/- Lemma: total programs can be extended. -/
theorem total_extend (p : Program) (τ : Trace) (σ : State) :
  p.Total → ValidTrace p τ →
  ∃ σ', p (τ.getLast?.getDflt (init)) σ' ∧
    ValidTrace p (τ ++ [σ']) := by
  intro h_total h_valid
  obtain ⟨σ', h_p⟩ := h_total (τ.getLast?.getDflt (init))
  use σ'
  constructor
  . exact h_p
  . simp_all

/- Theorem: the set of valid traces of a deterministic total program
   is a singleton. -/
theorem valid_traces_singleton (p : Program) (h_det : p.Deterministic) (h_tot : p.Total) :
  ∃! τ, ValidTrace p τ := by
  apply ExistsUnique.intro
  . obtain ⟨σ_init, _⟩ := h_tot (init)
    exact ⟨σ_init, sorry, sorry⟩
  . intro τ hτ
    obtain ⟨σ_init, hτ_init, hτ_valid⟩ := hτ
    -- Need to show τ = the unique trace
    sorry

end Program

/- Section: Additional properties of State -/

namespace State

/- The lattice of states (⊥ ≤ s ≤ ⊤). -/
def le (σ τ : State) : Prop :=
  ∀ x, AbstractValue.le (σ x) (τ x)

instance : Preorder State.le := by
  constructor
  . intro σ
    simp [le, AbstractValue.le_refl]
  . intro σ τ ρ
    simp [le]
    intro x
    apply AbstractValue.le_trans
    . apply Exists.choose_spec

def lt (σ τ : State) : Prop := σ.le τ ∧ ¬ τ.le σ

theorem init_le (σ : State) : (init : State).le σ := by
  simp [init, le, AbstractValue.bot_le]

theorem le_top (σ : State) : σ.le (fun _ => AbstractValue.top) := by
  simp [le, AbstractValue.le_top]

end State

/- Section: Trace well-foundedness -/

namespace Trace

/- Every non-empty valid trace has a first state. -/
def firstState (τ : Trace) : Option State := τ.head?

/- The set of states visited by a trace. -/
def statesVisited (τ : Trace) : Set State :=
  fun σ => ∃ i, i < τ.length ∧ τ.get? i = some σ

/- A trace is bounded if there is a state that is ≥ all visited states. -/
def Bounded (τ : Trace) : Prop :=
  ∃ σ, ∀ σ' ∈ statesVisited τ, σ'.le σ

/- Theorem: traces of total programs are bounded. -/
theorem total_trace_bounded (p : Program) (τ : Trace) :
  p.Total → ValidTrace p τ → τ.Bounded := by
  sorry

end Trace

end MetaProbe.AbstractTrace.Trace

/-- Theorem: traces of deterministic programs are unique. --/
theorem deterministic_trace_unique (p : Program) (τ1 τ2 : Trace) :
  p.Deterministic → ValidTrace p τ1 → ValidTrace p τ2 → τ1 = τ2 := by
  -- Deterministic programs have unique traces
  sorry

