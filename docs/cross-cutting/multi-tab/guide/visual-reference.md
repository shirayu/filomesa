# Multi-Tab Visual Reference

Use these compact diagrams when deciding ownership. The owner pages linked from
the guide remain the stable contracts.

## State Placement

```mermaid
flowchart TD
    Q0{Should the backend guarantee correctness?}
    Q0 -- yes --> Backend[Backend canonical state]
    Q0 -- no --> Q1{Should it survive refresh or restart?}
    Q1 -- no --> TabLocal[Tab-local state]
    Q1 -- yes --> Q2{Is it service coordination?}
    Q2 -- yes --> Private[Service-private browser state]
    Q2 -- no --> Public[Browser persisted state]
    Public --> Registry[Register scope, logout behavior, and tab sync behavior]
    Private --> Allowlist[Use the service-private allowlist]
```

Read the first question strictly. If correctness must hold across tabs,
devices, or workers, the backend owns it and browser state can only cache or
render it.

## Runtime Hint Lifecycle

```mermaid
flowchart LR
    Publish[Publisher emits a hint] --> Transport[BroadcastChannel or storage fallback]
    Transport --> Validate{Known, valid,\nfresh,\nnot duplicate,\nnot same-tab echo?}
    Validate -- no --> Ignore[Ignore]
    Validate -- yes --> Target[Targeted subscriber effect]
    Target --> Refetch[Backend verification or canonical refetch]
    Missed[Missed hint] -.-> Recovery[Route, focus, API, /me,\nstale query refetch]
    Recovery -.-> Refetch
```

The terminal node is backend verification or canonical refetch. Event payloads
can wake a tab, but they do not become source-of-truth state. Freshness checks
and recent duplicate suppression are bounded transport protections, not durable
delivery guarantees.

## Revision Baton

```mermaid
sequenceDiagram
    participant A as Tab A
    participant B as Backend
    participant C as Tab B

    Note over A,C: Both tabs observed revision 3
    A->>B: mutation expected_revision 3
    B-->>A: success revision 4
    A->>A: commit backend baton 4
    C->>B: mutation expected_revision 3
    B-->>C: SESSION_REVISION_CONFLICT current 4
    C->>B: canonical refetch
    B-->>C: history revision 4
    C->>C: commit backend baton 4
```

The conflict protects Tab A's write. Tab B must recover a new backend baton
before another persisted mutation reaches the backend.

## Saved, Visible, Settled

```mermaid
flowchart TD
    Action[User action completes] --> Evidence{Backend evidence covers\nrequired steps and targets?}
    Evidence -- no --> Unsaved[Not saved]
    Evidence -- yes --> Saved[Saved]
    Action --> Visible{Originating tab keeps\nresult visible?}
    Visible -- no --> RuntimeBug[Visible continuity bug]
    Visible -- yes --> StillVisible[Visible]
    Action --> History{Settled runtime history\nsnapshot applied?}
    History -- no --> Pending[Await reconciliation]
    History -- yes --> Settled[Settled canonical tree]
```

These branches can complete at different times. Do not use a visible result as
saved proof, or saved proof as authority to overwrite a newer visible branch.

## Stream-Safe Cross-Tab Apply

```mermaid
flowchart TD
    Hint[Same-session chat hint] --> Streaming{Current tab streaming\nor holding recoverable local content?}
    Streaming -- yes --> Defer[Defer apply and keep buffers]
    Streaming -- no --> Clean[Run targeted refetch]
    Defer --> Terminal[Stream terminal action]
    Terminal --> Reconcile[Runtime-history reconciliation]
    Clean --> Reconcile
    Reconcile --> Apply{Settled snapshot?}
    Apply -- yes --> Canonical[Apply through chat owner]
    Apply -- no --> Retry[Keep retry timing or recovery state]
```

Runtime hints may be urgent, but they still wait for the owner that can preserve
local visible continuity.
