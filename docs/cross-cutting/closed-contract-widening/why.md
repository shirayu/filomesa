# Why CCW Exists

## The problem: widening loses contract information silently

The repository defines closed string vocabularies (for example, a message
role that only takes a fixed set of values) as a Python `StrEnum` source of
truth, generated into TypeScript types and constants. Frontend code is meant
to carry that closed-vocabulary information through the type system rather
than downgrading it to an arbitrary string.

That information is easy to lose without any type error:

```ts
function label(role: string): string {
  return role;
}

label(MESSAGE_ROLE.USER); // TypeScript accepts this without complaint
```

`MESSAGE_ROLE.USER` is a generated closed-contract value, but the parameter
declares a plain `role: string`. The moment the call happens, the fact that
this value belongs to a closed vocabulary disappears. This is ordinary
TypeScript subtyping (a literal type widens to its supertype), and it is
completely legal -- there is no bug at this line, today.

## Why it matters later, not now

The cost of widening shows up when the contract changes, not when the value
first flows into a primitive-typed target:

| Future change | What widening breaks |
| --- | --- |
| A new value is added to the closed vocabulary | Code downstream of the `string` target has no exhaustiveness check, so a missing case is invisible until it fails at runtime |
| A value is renamed | Call sites that still use the generated type are caught by the compiler; call sites past the `string` boundary are not |
| The vocabulary is split into two separate contracts | Code past the `string` boundary can no longer tell which contract a value came from |
| A parser or validator is introduced at the boundary | There is no reliable signal for where raw values already entered, so the boundary cannot be drawn confidently |

CCW is not looking for bugs that exist today. It is making visible the places
where a future, perfectly ordinary change to a contract will silently stop
being enforced by the type system and lint.

## Why TypeScript resolving a type is not the same as lint being able to flag it

This is the central design difficulty, and the reason CCW's scope is
deliberately narrow.

TypeScript can fully resolve arbitrarily complex type graphs down to a final
type. For example:

```ts
type Box<T> = { value: T };
type Cond<B> = B extends true ? string : number;
declare function f(x: Box<string>): void;
```

TypeScript can tell you that `Box<string>`'s `value` field is `string`. But
whether a lint rule should treat an assignment into that field as "contract
widening" is a separate question. Once a value's path to a primitive target
runs through a generic, conditional, or mapped type graph, it becomes hard to
tell whether the checker is looking at a genuine widening or an artifact of
how the type graph happened to resolve. Reporting the former as if it were
proven produces false positives, and false positives against a widely-used
checker erode trust in it quickly -- developers start reaching for exemptions
reflexively rather than as a considered decision.

An earlier design shape for this checker tried the opposite approach: resolve
everything TypeScript can resolve, flag it, and then carve out exceptions as
false positives are discovered. That shape does not converge. Every review
pass surfaces another type-graph shape that was never considered, the
exclusion list grows without bound, and the checker's actual guarantee
becomes impossible to state precisely.

## The resulting design: conservative trusted-candidate

The design inverts that order: **explicitly trust only the minimal set of
cases the checker can be fully responsible for, and treat everything else as
unproven rather than guessing.**

- Only two type provenances are trusted: **direct** (the target's type
  annotation is itself a primitive, with no intervening alias) and
  **non_generic_alias** (a chain of concrete, non-generic type aliases that
  bottoms out in a primitive).
- Type graphs through generic, conditional, mapped, and utility types are not
  one blanket classification. Plausible extensions are **future rejection**;
  shapes excluded by the current policy are **unsupported rejection**. The
  exact distinction depends on the destination and owner shape, as listed in
  [Scope and Decisions](scope-and-decisions.md#scope-tiers-every-case-falls-into-exactly-one-of-five-buckets).
- False negatives (a real widening that CCW stays silent on) are an accepted
  cost. False positives (CCW flagging code that is not actually a widening)
  are not.

This means CCW's reported surface is deliberately smaller than what
TypeScript could tell you if asked. Widening the trusted surface is a
considered scope change, not something that should happen incidentally as a
side effect of refactoring the checker's internals -- see
[Scope and Decisions](scope-and-decisions.md) for how that scope is kept explicit,
[Acceptance Contract](acceptance.md) for how it is proven and changed, and
[Ownership](ownership.md) for when "future support" gets reconsidered.

## Why this is not the same thing as the Semantic Types policy

[Semantic Types](../semantic-types.md) and CCW are easy to conflate because
they talk about the same kind of value (a closed-contract brand or string
crossing a boundary), but they answer different questions and exist for
different reasons.

Semantic Types is the **policy**: a statement of what a correctly-designed
boundary looks like for policy-covered identifiers, byte sizes, and closed
string vocabularies -- parse at the edge, carry the typed value through
domain-facing code, don't invent local brand aliases. It is a design rule a
reviewer or an author applies by judgment, and it covers boundary shapes CCW
does not attempt at all: interprocedural flow, nested object paths,
array/tuple targets, callback parameters.

CCW is one **mechanical, intentionally partial enforcement layer** underneath
that rule. It does not encode the policy itself -- it cannot tell you that a
new identifier concept should get its own branded type, or that a filename
field belongs to a narrower contract than "filename" in general. What it can
do is prove, for a narrow and explicitly bounded set of syntactic shapes, that
a specific expression violates the rule right now, without guessing at
target provenances it cannot trust. That narrowness is not a limitation to be
apologized for; it is the same conservative trusted-candidate design decision
explained above, applied to keep an automated checker from overreaching a rule
that is otherwise enforced by review judgment.

Concretely, this is why the two use separate exemption vocabularies
(`primitive-type-exempt` for Semantic Types, `closed-contract-boundary-exempt`
for CCW's own findings -- see [Ownership](ownership.md)): suppressing a
Semantic Types review comment says nothing about whether CCW would have
flagged the same line, and vice versa. Clearing CCW's findings on a file is
evidence that the syntactic shapes it can prove are clean; it is not evidence
that the file satisfies the Semantic Types policy as a whole.
