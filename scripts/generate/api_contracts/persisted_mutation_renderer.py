"""Render persisted mutation frontend API contracts."""

from __future__ import annotations

from enum import StrEnum

from filomesa.usecase.common.persisted_mutation_policy import (
    PersistedMutationCallerKind,
    PersistedMutationConflictPolicy,
    PersistedMutationId,
    PersistedMutationRevisionBatonSource,
    PersistedMutationStepKind,
    PersistedMutationStreamKind,
)


def _render_enum_object(
    object_name: str,
    type_name: str,
    values: type[StrEnum],
) -> list[str]:
    lines = [f"export const {object_name} = {{"]
    for item in values:
        if item.name.startswith("_"):
            continue
        lines.append(f'  {item.name}: "{item.value}",')
    lines.extend(
        [
            "} as const;",
            "",
            f"export type {type_name} = (typeof {object_name})[keyof typeof {object_name}];",
            "",
        ]
    )
    return lines


def _render_literal_enum_contract(
    object_name: str,
    type_name: str,
    values: type[StrEnum],
) -> list[str]:
    return _render_enum_object(object_name, type_name, values)


def render_persisted_mutation_contracts() -> list[str]:
    lines: list[str] = []
    enum_contracts = (
        ("PERSISTED_MUTATION_ID", "PersistedMutationId", PersistedMutationId),
        ("PERSISTED_MUTATION_STEP_KIND", "PersistedMutationStepKind", PersistedMutationStepKind),
        ("PERSISTED_MUTATION_CONFLICT_POLICY", "PersistedMutationConflictPolicy", PersistedMutationConflictPolicy),
        (
            "PERSISTED_MUTATION_REVISION_BATON_SOURCE",
            "PersistedMutationRevisionBatonSource",
            PersistedMutationRevisionBatonSource,
        ),
        ("PERSISTED_MUTATION_CALLER_KIND", "PersistedMutationCallerKind", PersistedMutationCallerKind),
        ("PERSISTED_MUTATION_STREAM_KIND", "PersistedMutationStreamKind", PersistedMutationStreamKind),
    )
    for object_name, type_name, values in enum_contracts:
        lines.extend(_render_literal_enum_contract(object_name, type_name, values))
    lines.extend(
        [
            "export type PersistedMutationExecutionEvidence = {",
            "  mutation_id: PersistedMutationId;",
            "  persisted_step_kind: PersistedMutationStepKind;",
            "  conflict_policy: PersistedMutationConflictPolicy;",
            "  source: PersistedMutationRevisionBatonSource;",
            "  caller_kind: PersistedMutationCallerKind;",
            "  session_id: SessionId;",
            "  session_revision: SessionRevision;",
            "  message_id?: MessageId | null;",
            "  deleted_source_message_id?: MessageId | null;",
            "  stream_kind?: PersistedMutationStreamKind | null;",
            "  replayed: boolean;",
            "};",
            "",
            "export type PersistedMutationEvidenceByStep = Partial<Record<",
            "  PersistedMutationStepKind,",
            "  PersistedMutationExecutionEvidence",
            ">>;",
            "",
        ]
    )
    return lines
