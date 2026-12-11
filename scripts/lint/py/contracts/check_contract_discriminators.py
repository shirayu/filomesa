"""Verify that discriminated union discriminator fields are required literals in generated contracts.

Checks four surfaces:
  1. backend content_part.py — each ContentPart variant's `type` field must use
     Field(...) (no default) and a *TypeField alias with WithJsonSchema const.
  2. frontend/src/types/api/types.gen.ts — each Part type must expose
     `type: '<value>'` (required, not optional `type?: ...`).
  3. frontend/src/types/api/zod.gen.ts — each Part Zod schema must use
     `z.literal('...')` for `type`, not followed by `.optional()`.
  4. frontend/src/types/workflow/types.gen.ts — same structure as (2).

The checked variants are derived from the ContentPart union itself (see
_derive_content_part_variants), so adding a new part variant is picked up
automatically and there is no hand-maintained list to drift.
"""

from __future__ import annotations

import ast
import re
import sys
from pathlib import Path
from typing import get_args, get_origin

from pydantic import BaseModel, ConfigDict, Tag

from filomesa.domain.value_objects.content_part import ContentPart, ContentPartType


def _derive_content_part_variants() -> tuple[tuple[tuple[str, str], ...], tuple[str, ...]]:
    """Derive checked variants and exempt variants from the ContentPart union.

    This is the single source of truth: the union arms in content_part.py drive
    the lint, so a newly added part variant is picked up automatically and a
    hand-maintained copy can never drift out of sync.

    Each arm is ``Annotated[Model, Tag(value)]``. A variant is "checked" when its
    Tag is a ``ContentPartType`` member (i.e. it has a fixed ``type`` literal).
    Any other Tag (e.g. the ``"__unknown__"`` fallback) has no fixed literal by
    design, so it is exempt from the required-const-literal contract.
    """
    inner, *_ = get_args(ContentPart)  # Annotated[Union[...], Discriminator]
    if get_origin(inner) is None:  # pragma: no cover — guards against refactors
        raise TypeError("ContentPart is expected to wrap a Union of Annotated arms")

    checked: list[tuple[str, str]] = []
    exempt: list[str] = []
    known_values = {member.value for member in ContentPartType}
    for arm in get_args(inner):
        model, *arm_meta = get_args(arm)
        tags = [meta for meta in arm_meta if isinstance(meta, Tag)]
        if not tags:  # pragma: no cover — guards against refactors
            raise TypeError(f"ContentPart arm {model.__name__} is missing a Tag(...)")
        tag_value = str(tags[0].tag)
        if tag_value in known_values:
            checked.append((model.__name__, tag_value))
        else:
            exempt.append(model.__name__)
    return tuple(checked), tuple(exempt)


CONTENT_PART_VARIANTS, _DISCRIMINATOR_EXEMPT_VARIANTS = _derive_content_part_variants()

_BACKEND_CONTENT_PART = Path("filomesa/domain/value_objects/content_part.py")
_FRONTEND_API_TYPES = Path("frontend/src/types/api/types.gen.ts")
_FRONTEND_API_ZOD = Path("frontend/src/types/api/zod.gen.ts")
_FRONTEND_WORKFLOW_TYPES = Path("frontend/src/types/workflow/types.gen.ts")


def _repo_root() -> Path:
    path = Path(__file__).resolve()
    scripts_index = path.parts.index("scripts")
    return Path(*path.parts[:scripts_index])


class Violation(BaseModel):
    model_config = ConfigDict(frozen=True)

    path: Path
    line: int
    message: str

    def __str__(self) -> str:
        return f"{self.path}:{self.line}: {self.message}"


# ---------------------------------------------------------------------------
# Backend AST check
# ---------------------------------------------------------------------------


def _is_field_ellipsis(node: ast.expr) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "Field"
        and len(node.args) == 1
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value is ...
    )


def check_backend(root: Path) -> list[Violation]:
    path = root / _BACKEND_CONTENT_PART
    try:
        source = path.read_text(encoding="utf-8")
    except OSError as exc:
        return [Violation(path=path, line=1, message=f"cannot read file: {exc}")]
    try:
        tree = ast.parse(source, filename=str(path))
    except SyntaxError as exc:
        return [Violation(path=path, line=exc.lineno or 1, message=f"syntax error: {exc.msg}")]

    violations: list[Violation] = []
    variant_names = {name for name, _ in CONTENT_PART_VARIANTS}
    found: set[str] = set()

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef) or node.name not in variant_names:
            continue
        found.add(node.name)
        type_field = next(
            (
                item
                for item in node.body
                if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name) and item.target.id == "type"
            ),
            None,
        )
        if type_field is None:
            violations.append(Violation(path=path, line=node.lineno, message=f"{node.name} is missing a 'type' field"))
            continue
        if type_field.value is None:
            violations.append(
                Violation(
                    path=path,
                    line=type_field.lineno,
                    message=f"{node.name}.type has no default — expected Field(...) to make it required",
                )
            )
        elif not _is_field_ellipsis(type_field.value):
            violations.append(
                Violation(
                    path=path,
                    line=type_field.lineno,
                    message=(
                        f"{node.name}.type default must be Field(...) (required); "
                        "found a different default which makes the field optional"
                    ),
                )
            )
        annotation = type_field.annotation
        has_type_field_alias = isinstance(annotation, ast.Name) and annotation.id.endswith("TypeField")
        if not has_type_field_alias:
            violations.append(
                Violation(
                    path=path,
                    line=type_field.lineno,
                    message=(
                        f"{node.name}.type annotation must use a *TypeField alias "
                        "with WithJsonSchema const to emit a required literal in the generated schema"
                    ),
                )
            )

    for name, _ in CONTENT_PART_VARIANTS:
        if name not in found:
            violations.append(
                Violation(path=path, line=1, message=f"registered variant {name} not found in {_BACKEND_CONTENT_PART}")
            )

    return violations


# ---------------------------------------------------------------------------
# TypeScript types.gen.ts / workflow/types.gen.ts check
# ---------------------------------------------------------------------------

# regex: justified - matches a generated TS `export type Foo = {` declaration line
_TS_TYPE_DECL = re.compile(r"^export type (\w+) = \{")
# regex: justified - extracts the discriminator literal from a generated TS `type: "x";` field line
_TS_TYPE_REQUIRED = re.compile(r"""^\s+type: ['"]([^'"]+)['"];""")
# regex: justified - detects an optional `type?:` discriminator field in generated TS
_TS_TYPE_OPTIONAL = re.compile(r"^\s+type\?:")


def check_ts_types(root: Path, rel_path: Path) -> list[Violation]:
    path = root / rel_path
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [Violation(path=path, line=1, message=f"cannot read file: {exc}")]

    violations: list[Violation] = []
    variant_map = dict(CONTENT_PART_VARIANTS)
    variant_names = set(variant_map)
    current_type: str | None = None
    brace_depth = 0

    for lineno, raw in enumerate(lines, start=1):
        m = _TS_TYPE_DECL.match(raw)
        if m:
            name = m.group(1)
            current_type = name if name in variant_names else None
            brace_depth = 1 if current_type else 0
            continue
        if current_type is None:
            continue
        brace_depth += raw.count("{") - raw.count("}")
        if brace_depth <= 0:
            current_type = None
            brace_depth = 0
            continue
        if _TS_TYPE_OPTIONAL.match(raw):
            violations.append(
                Violation(
                    path=path,
                    line=lineno,
                    message=(
                        f"{current_type}.type is optional (`type?:`) in generated TypeScript; "
                        "discriminator fields must be required literals"
                    ),
                )
            )
        elif m2 := _TS_TYPE_REQUIRED.match(raw):
            actual = m2.group(1)
            expected = variant_map[current_type]
            if actual != expected:
                violations.append(
                    Violation(
                        path=path,
                        line=lineno,
                        message=f"{current_type}.type literal is '{actual}' but expected '{expected}'",
                    )
                )

    return violations


# ---------------------------------------------------------------------------
# Zod schema check
# ---------------------------------------------------------------------------

# regex: justified - matches a generated Zod `export const zFoo = z.object({` declaration line
_ZOD_DECL = re.compile(r"^export const (z\w+) = z\.object\(\{")
# regex: justified - extracts the discriminator literal from a generated Zod `type: z.literal('x')` field line
_ZOD_TYPE_LITERAL = re.compile(r"^\s+type: z\.literal\('([^']+)'\),?$")
# regex: justified - detects an optional discriminator field in generated Zod (`.optional()` on `type: z.literal(...)`)
_ZOD_TYPE_OPTIONAL = re.compile(r"^\s+type: z\.literal\([^)]+\).*\.optional\(\)")
# regex: justified - matches any Zod `type:`/`type?:` discriminator field line
_ZOD_TYPE_FIELD = re.compile(r"^\s+type\??\s*:")


def check_zod(root: Path) -> list[Violation]:
    path = root / _FRONTEND_API_ZOD
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return [Violation(path=path, line=1, message=f"cannot read file: {exc}")]

    violations: list[Violation] = []
    variant_map = dict(CONTENT_PART_VARIANTS)
    variant_names = set(variant_map)
    current_variant: str | None = None
    paren_depth = 0
    type_field_seen = False

    for lineno, raw in enumerate(lines, start=1):
        m = _ZOD_DECL.match(raw)
        if m:
            zod_name = m.group(1)
            candidate = zod_name[1:] if zod_name.startswith("z") else None
            current_variant = candidate if candidate in variant_names else None
            paren_depth = 1 if current_variant else 0
            type_field_seen = False
            continue
        if current_variant is None:
            continue
        paren_depth += raw.count("(") - raw.count(")")
        if paren_depth <= 0:
            if not type_field_seen:
                violations.append(
                    Violation(
                        path=path,
                        line=lineno,
                        message=(
                            f"z{current_variant} Zod schema has no 'type' field — "
                            "discriminator must be present as z.literal(...)"
                        ),
                    )
                )
            current_variant = None
            paren_depth = 0
            continue
        if _ZOD_TYPE_OPTIONAL.search(raw):
            type_field_seen = True
            violations.append(
                Violation(
                    path=path,
                    line=lineno,
                    message=f"z{current_variant}.type uses z.literal(...).optional(); discriminator must be required",
                )
            )
        elif m2 := _ZOD_TYPE_LITERAL.match(raw):
            type_field_seen = True
            actual = m2.group(1)
            expected = variant_map[current_variant]
            if actual != expected:
                violations.append(
                    Violation(
                        path=path,
                        line=lineno,
                        message=f"z{current_variant}.type literal is '{actual}' but expected '{expected}'",
                    )
                )
        elif _ZOD_TYPE_FIELD.match(raw):
            type_field_seen = True
            violations.append(
                Violation(
                    path=path,
                    line=lineno,
                    message=f"z{current_variant}.type must use z.literal(...); found a non-literal type definition",
                )
            )

    return violations


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_check(root: Path | None = None) -> list[Violation]:
    """Return all violations. Pure function; no side effects."""
    if root is None:
        root = _repo_root()
    violations: list[Violation] = []
    violations.extend(check_backend(root))
    violations.extend(check_ts_types(root, _FRONTEND_API_TYPES))
    violations.extend(check_zod(root))
    violations.extend(check_ts_types(root, _FRONTEND_WORKFLOW_TYPES))
    return violations


def main() -> int:
    violations = run_check()
    if not violations:
        print("Contract discriminator check passed.")
        return 0
    for v in violations:
        print(v)
    return 1


if __name__ == "__main__":
    sys.exit(main())
