# Backend / Architecture / Overview

The backend follows Clean Architecture. The dependency rule is the contract:
outer layers may depend inward, inner layers must not depend outward. This keeps
domain behavior portable, use cases testable, and infrastructure replaceable.

## Layer Responsibilities

Domain owns business language and invariants. Entities, value objects, domain
services, repository Protocols, semantic types, and error codes live here. Domain
code must not import persistence, HTTP, framework, settings, or provider
implementation details.

Use cases own orchestration. They coordinate domain objects, repositories,
transaction boundaries, authorization decisions that belong to application
behavior, and application-facing result models. Repository access goes through
`UnitOfWorkInterface` unless a documented read-only or non-transactional
exemption applies.

Infrastructure owns technical integration. Database models, repository
implementations, provider adapters, storage adapters, configuration loading,
schedulers, and external clients live here. Infrastructure translates external
failure modes into application errors before crossing inward.

Presentation owns transport. FastAPI routes, request/response schemas,
authentication dependencies, and SSE framing live here. The shared HTTP error
adapter owns status conversion at the framework boundary.
It should be thin: parse, authorize at the transport boundary, call a use case,
and serialize the result.

## Boundary Contracts

- Domain repository Protocols are registered on `UnitOfWorkInterface` or marked
  with a reasoned `# lint: uow-exempt - <reason>`.
- I/O boundaries use Pydantic models. Raw dictionaries are acceptable only as
  opaque external payloads before validation or as explicitly documented escape
  hatches.
- Domain and use-case validation models may use `pydantic` and `pydantic_core`.
  These are the only approved third-party packages in those layers, with one
  scoped exception: `ChatParams` imports `openai.types` because the SDK request
  param types are the source of truth for the OpenAI-compatible request
  contract. Removing that dependency is a separate decision. The architecture
  import-policy check owns the allowlist and the exception.
- Closed string contracts originate as Python `StrEnum` and flow to frontend via
  generated artifacts.
- Semantic IDs and byte-size-like values use the configured semantic types at
  boundaries instead of plain primitives.
- Wire formats that are strings for compatibility, including URL path values
  and serialized credential claims, stay string-shaped only at the serialization boundary. The
  parser, Pydantic model, or token helper owns conversion to domain semantic
  types before the value reaches use cases or repositories.
- Application errors use `AppException` and codes from
  `domain/errors/codes.py`; HTTP mapping is generated/checked from the canonical
  error-code set.
- Console output goes through `filomesa.infrastructure.console.rich_console`
  helpers instead of direct `print`.

## Why This Design

The system integrates mutable infrastructure: databases, object storage, LLM
providers, browser clients, and generated contracts. Clean layer boundaries keep
that volatility out of domain behavior. Use cases are the point where a user
intent becomes a transaction, so they are the right place for commit/rollback,
authorization that depends on application state, and cross-repository
coordination.

The architecture intentionally prefers regenerating contracts and fixing call
sites over preserving old aliases. Compatibility should be explicit and paid for
only when product behavior requires it.

## Verification

Architecture rules are enforced by lint and tests rather than by duplicating
complete file inventories in docs. Use `task -a | grep lint:` to discover the
current check names, and run targeted architecture checks when changing layer
boundaries, repositories, contracts, or generated schemas.

Related documents:

- [Entities](entities.md)
- [Use Cases](usecases.md)
- [Repository And Unit Of Work](repository_persistence.md)
- [Data Integrity](data_integrity.md)
- [Configuration](configuration.md)
- [Providers](providers.md)
- [Error Handling](error_handling.md)
