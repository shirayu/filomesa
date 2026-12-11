# Contract Proof Review

Contract-driven tasks must prove the contract they claim to close. A related
test, representative fixture, or code reading is not enough when the completion
criterion promises exhaustive behavior.

## Proof Shapes

Use these proof shapes consistently:

- representative proof: one or a few realistic paths through the system;
- exhaustive contract proof: every row in a closed vocabulary or inventory is
  consumed by an independently owned expected case;
- mutation proof: changing one owned field, branch, or state produces the
  expected failure instead of a silent pass;
- round-trip proof: real persistence, generated artifact, or API boundary output
  is read back and compared with an independently owned expected value;
- non-effect proof: rejected input leaves each owned side-effect surface
  unchanged, such as persisted rows, settlement state, graph shape, revisions,
  external provider authority, generated artifacts, or emitted events.

## Review Requirements

A representative integration test proves that one important path works; it does
not prove an `all`, `each`, `every`, `1 field at a time`, `literal expected`,
`round-trip`, or `non-effect` completion criterion. For those criteria, the
review must identify the required contract set, the evidence set that actually
exercises it, and any set difference.

Code reading may support the judgment, but it must not be reported as machine
proof. Do not treat the implemented assertion set, test names, or parameterized
values as the source inventory unless another independently owned check proves
that they exactly consume the contract inventory.

When a task owns a contract inventory or proof fixture, map each completion
criterion to the required proof shape before accepting the task. Missing
evidence for the task's own completion criteria is a blocker, even when the
production code appears to implement the intended behavior.
