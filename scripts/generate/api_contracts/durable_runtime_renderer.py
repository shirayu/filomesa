"""Render the durable settlement runtime frontend contract."""

from enum import StrEnum

from filomesa.domain.value_objects.durable_runtime_contract import (
    RUNTIME_CONTRACT_VERSION,
    RUNTIME_CONTRACT_VERSION_HEADER,
    CutoverState,
    DurableActionKind,
    PresentationOriginKind,
    RuntimeEndpointId,
    TerminalHandoffReason,
)


def _render_enum(object_name: str, type_name: str, enum: type[StrEnum]) -> list[str]:
    lines = [f"export const {object_name} = {{"]
    lines.extend(f'  {item.name}: "{item.value}",' for item in enum)
    lines.extend(
        [
            "} as const;",
            f"export type {type_name} = (typeof {object_name})[keyof typeof {object_name}];",
            "",
        ]
    )
    return lines


def render_durable_runtime_contracts() -> list[str]:
    lines = [
        f"export const RUNTIME_CONTRACT_VERSION = {int(RUNTIME_CONTRACT_VERSION)} as const;",
        "export type RuntimeContractVersion = typeof RUNTIME_CONTRACT_VERSION;",
        f'export const RUNTIME_CONTRACT_VERSION_HEADER = "{RUNTIME_CONTRACT_VERSION_HEADER}" as const;',
        "",
    ]
    for object_name, type_name, enum in (
        ("RUNTIME_ENDPOINT_ID", "RuntimeEndpointId", RuntimeEndpointId),
        ("DURABLE_ACTION_KIND", "DurableActionKind", DurableActionKind),
        ("TERMINAL_HANDOFF_REASON", "TerminalHandoffReason", TerminalHandoffReason),
        ("CUTOVER_STATE", "CutoverState", CutoverState),
        ("PRESENTATION_ORIGIN_KIND", "PresentationOriginKind", PresentationOriginKind),
    ):
        lines.extend(_render_enum(object_name, type_name, enum))
    lines.extend(
        [
            "export type RuntimeTerminalHandoff =",
            '  | { kind: "auth-required" }',
            '  | { kind: "session-gone"; session_id: SessionId }',
            '  | { kind: "upgrade-required"; expected_version: RuntimeContractVersion }',
            '  | { kind: "contract-failure"; cause: string }',
            '  | { kind: "transient-exhausted"; attempts: 5 };',
            "",
            "export type DurableControlFrame = {",
            "  action_id: ActionId;",
            "  request_correlation_id: RequestCorrelationId;",
            "  assistant_message_id: MessageId;",
            "  action_kind: DurableActionKind;",
            "};",
            "",
        ]
    )
    return lines
