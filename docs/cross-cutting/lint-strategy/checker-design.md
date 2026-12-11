# Checker Design

Third-party tools catch language-level issues. Project-specific checks encode
contracts such as architecture boundaries, provider ownership, and generated
contract consumption as machine-checked gates rather than relying on prose.

Before building a checker that re-derives binding, scope, data flow, or type
information already computed by the language tooling, prefer a runtime guard,
a narrower type, or a factory that makes invalid states unrepresentable.
Hand-rolled resolution accumulates syntactic special cases and creates false
negatives. Use a custom analysis only when those alternatives cannot close the
gap, and restrict it to a closed, enumerable form set.

A checker's tests follow the same discipline. For fixture-driven tests over a
closed inventory, construct shared compiler state once per file or `describe`
block instead of once per case. Keep independent construction only when the
assertion requires independent state, such as proving values from separate
TypeScript programs are untrusted.
