"""Render frontend constants and types from string enums."""

from enum import StrEnum


def render_enum_object(
    object_name: str,
    type_name: str,
    values: type[StrEnum],
    *,
    source_type_name: str | None = None,
) -> list[str]:
    lines = [f"export const {object_name} = {{"]
    for item in values:
        if item.name.startswith("_"):
            continue
        lines.append(f'  {item.name}: "{item.value}",')
    source_type = source_type_name or f'import("./types.gen").{type_name}'
    lines.extend(
        [
            f"}} as const satisfies Record<string, {source_type}>;",
            "",
            f"export type {type_name} = (typeof {object_name})[keyof typeof {object_name}];",
            "",
        ]
    )
    return lines
