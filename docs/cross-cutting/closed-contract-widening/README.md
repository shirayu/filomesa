# Cross-Cutting / Closed-Contract Widening

This directory records the owner contract for the `closed-contract-widening`
(CCW) frontend checker: why it exists, how it decides what to flag, the
stable concepts behind its design, and who owns which part of it.

CCW catches a specific class of silent information loss in frontend
TypeScript code: a value that started as a generated brand or closed string
type gets assigned, passed, or returned to a plain-primitive destination, and
the compiler accepts it because primitives are a supertype. CCW reports the
widening as `CCW000`; it reports a recognized but invalid, unused, or misplaced
CCW exemption directive as `CCW001`.

See [Semantic Types](../semantic-types.md) for the separate policy on how
policy-covered values should cross boundaries in the first place. That page
states the rule: what a correctly-typed boundary looks like, for both
policy-covered identifiers/byte sizes and closed string vocabularies. CCW is
not that rule; it is one, deliberately incomplete, mechanical enforcement
layer underneath it. It catches only the subset of rule violations where a
closed-contract value provably widens to a plain primitive at a supported
destination whose target provenance CCW can trust -- see
[Why CCW Exists](why.md) for why that subset is intentionally narrower than
the rule itself. Semantic Types owns the policy; this directory owns what the
checker can and cannot prove about violations of that policy in frontend
code.

## How to read this directory

| Page | Answers |
| --- | --- |
| [Why CCW Exists](why.md) | What problem is CCW solving, and why can't lint just follow whatever TypeScript can resolve? |
| [Core Concepts](concepts.md) | What do trust/payload, owner/leaf, slot, and fail-closed mean, and why do they matter? |
| [Detection Pipeline](pipeline.md) | Which stages transform an expression, and what may each stage consume or change? |
| [Scope and Decisions](scope-and-decisions.md) | Which scenarios does CCW guarantee, what does no finding mean, and which final outcome wins? |
| [Classification Rules](classification-rules.md) | Which stable Classifier rules determine trusted and rejected target provenance? |
| [Extraction Rules](extraction-rules.md) | Which stable Extractor and Metadata resolver rules determine destination slots, owner/leaf evidence, and declaration identity? |
| [Implementation Map](implementation.md) | Which concrete types, functions, and modules implement each concept and pipeline stage? |
| [Acceptance Contract](acceptance.md) | How is the claimed scope independently proven, frozen, and safely changed? |
| [Ownership](ownership.md) | Who owns vocabulary, source identity, reviewed boundaries, exemptions, and remediation policy? |
| [Scope Reference](scope-reference.md) | Generated from the acceptance inventory: which exact cases fall into which tier today? |

## Owning quality gates

CCW has two lint entry points with separate responsibilities:

- `lint:contracts:closed-contract-widening` validates the CCW policy,
  generated vocabulary and required-scenario artifacts, acceptance inventory,
  and generated scope reference.
- `lint:contracts:semantic-types:frontend` scans production frontend sources
  and emits the runtime-usage diagnostics `CCW000` and `CCW001` alongside the
  frontend semantic-type diagnostics.

Both run under the repository's aggregate contract gates. A clean artifact or
config check does not establish that frontend usage is clean, and a usage scan
does not replace policy and generated-artifact validation.

## The one thing to remember

The absence of a `CCW000` finding is not evidence that a boundary is safe. It
can mean the target is a reviewed or exempted boundary, or it can mean the
case falls outside the checker's supported scope and was never evaluated.
[Scope and Decisions](scope-and-decisions.md) explains the scope tiers that make this
distinction precise.
