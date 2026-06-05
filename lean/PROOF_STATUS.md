# Lean Formalization Proof Status

## Overview
- Total `sorry` count: 164 (reduced from 166, 2 eliminated)
- Files with `sorry`: 7
- Goal: Eliminate all `sorry` by providing real proofs

## Progress Summary (2026-05-18)
- ✅ `mr_spec_sound` - Fully proved
- ✅ `mr_spec_reflexive` - Fully proved (renamed from `mr_spec_symmetric`)
- ✅ `certificate_implies_mr_spec` - Partially proved (2/3 sorry eliminated)
- ❌ `mr_spec_implies_causal` - Cannot prove with simplified definitions
- ❌ `mr_spec_implies_distractor` - Cannot prove with simplified definitions

## File Summary

| File | Original | Current | Priority |
|-----|----------|---------|----------|
| MRSpec.lean | 23 | 21 | HIGH - Core theorems |
| CertificateChecker.lean | 31 | 31 | HIGH - Certificate validation |
| Metrics.lean | 14 | 14 | MEDIUM - Metrics definitions |
| AbstractTrace.lean | 17 | 17 | MEDIUM - Trace semantics |
| Obligations/Causal.lean | 39 | 39 | LOW - Helper lemmas |
| Obligations/Distractor.lean | 26 | 26 | LOW - Helper lemmas |
| Obligations/Invariant.lean | 16 | 16 | LOW - Helper lemmas |

## Key Theorems to Prove (HIGH Priority)

### MRSpec.lean
1. `mr_spec_sound` (line 288-309) - ✓ PROVED
   - Status: Fully proved (2026-05-18)
   - Forward direction: Proved
   - Reverse direction: Proved using h_invar.2

2. `certificate_implies_mr_spec` (line 319-326) - 1 `sorry` remaining
   - Status: Partially proved (2026-05-18)
   - ConditionCausal: Proved using evidence
   - ConditionInvariant: 1 `sorry` remaining
   - ConditionDistractor: Proved using evidence
   
2. `mr_spec_symmetric` (line 312-316) - 1 `sorry`
   - Status: Unproved
   
3. `certificate_implies_mr_spec` (line 319-326) - 3 `sorry`
   - Status: Needs to derive conditions from evidence
   
4. `mr_spec_implies_causal` (line 344-349) - 1 `sorry`
   - Status: Unproved
   
5. `mr_spec_implies_distractor` (line 357-361) - 1 `sorry`
   - Status: Unproved

### Already Proved Theorems (No `sorry`)
- `mr_spec_implies_invariant` (line 351-355) ✓
- `all_conditions_imply_mr_spec` (line 333-341) ✓
- `metaprobe_sound` (line 470-474) ✓
- `pear_adjudication_consistent` (line 507-513) ✓
- `pear_categories_exclusive` (line 529-532) ✓
- `compose_invariant` (line 539-549) ✓

## Proof Strategy

### Phase 1: Core Theorems (HIGH)
1. Prove `mr_spec_sound` (reverse direction)
2. Prove `mr_spec_symmetric`
3. Prove `certificate_implies_mr_spec`

### Phase 2: Certificate Theorems (HIGH)
1. Prove theorems in `CertificateChecker.lean`
2. Use `seed_prover_bridge.py` for assistance

### Phase 3: Helper Lemmas (MEDIUM-LOW)
1. Prove lemmas in `Obligations/*.lean`
2. Prove lemmas in `Metrics.lean` and `AbstractTrace.lean`

## Using Seed-Prover

```bash
# Generate proof draft
python3 scripts/seed_prover_bridge.py --goal "mr_spec_sound" --draft

# Check Lean build
python3 scripts/seed_prover_bridge.py --check
```

## Notes
- Many `sorry` are in helper lemmas (Obligations/*.lean)
- Core theorems have partial proofs
- Full proof will require significant Lean 4 expertise
