"""Closed path-matcher algebra for application route composition."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, model_validator
from starlette.convertors import FloatConvertor, IntegerConvertor, PathConvertor, StringConvertor, UUIDConvertor
from starlette.routing import compile_path

from filomesa.domain.errors.codes import ServerErrorCode
from filomesa.domain.errors.exceptions import AppException


class PathConvertorKind(StrEnum):
    STRING = "string"
    PATH = "path"
    INTEGER = "integer"
    FLOAT = "float"
    UUID = "uuid"


class PathSegmentSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    literal: str | None = None
    parameter: str | None = None
    convertor: PathConvertorKind | None = None

    @model_validator(mode="after")
    def validate_closed_shape(self) -> PathSegmentSpec:
        is_literal = self.literal is not None and self.parameter is None and self.convertor is None
        is_parameter = self.literal is None and self.parameter is not None and self.convertor is not None
        if not (is_literal or is_parameter):
            raise ValueError("path segment must be exactly one literal or typed parameter")
        return self


class PathMatcherSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    path_template: str
    segments: tuple[PathSegmentSpec, ...]


def _convertor_kind(convertor: object) -> PathConvertorKind | None:
    for convertor_type, kind in (
        (StringConvertor, PathConvertorKind.STRING),
        (PathConvertor, PathConvertorKind.PATH),
        (IntegerConvertor, PathConvertorKind.INTEGER),
        (FloatConvertor, PathConvertorKind.FLOAT),
        (UUIDConvertor, PathConvertorKind.UUID),
    ):
        if type(convertor) is convertor_type:
            return kind
    return None


def build_path_matcher(path_template: str, convertors: Mapping[str, object]) -> PathMatcherSpec:
    segments: list[PathSegmentSpec] = []
    for segment in path_template.strip("/").split("/") if path_template != "/" else ():
        parameter = _parse_parameter_segment(segment)
        if parameter is None:
            if "{" in segment or "}" in segment:
                raise AppException(
                    ServerErrorCode.CONFIGURATION_ERROR, f"mixed or unknown path segment is unsupported: {segment}"
                )
            segments.append(PathSegmentSpec(literal=segment))
            continue
        kind = _convertor_kind(convertors.get(parameter))
        if kind is None:
            raise AppException(
                ServerErrorCode.CONFIGURATION_ERROR, f"unknown path convertor is unsupported: {parameter}"
            )
        segments.append(PathSegmentSpec(parameter=parameter, convertor=kind))
    return PathMatcherSpec(path_template=path_template, segments=tuple(segments))


def _parse_parameter_segment(segment: str) -> str | None:
    """Parse a complete Starlette-style parameter segment without regex matching."""
    if not (segment.startswith("{") and segment.endswith("}")):
        return None
    body = segment[1:-1]
    parameter, separator, convertor = body.partition(":")
    if not parameter or "}" in body or (separator and not convertor):
        return None
    return parameter


def build_template_matcher(path_template: str) -> PathMatcherSpec:
    _regex, path_format, convertors = compile_path(path_template)
    return build_path_matcher(path_format, convertors)


def _literal_matches(kind: PathConvertorKind, literal: str) -> bool:
    if kind == PathConvertorKind.STRING:
        return bool(literal)
    if kind == PathConvertorKind.PATH:
        return True
    if kind == PathConvertorKind.INTEGER:
        return literal.isascii() and literal.isdigit()
    if kind == PathConvertorKind.FLOAT:
        whole, separator, fraction = literal.partition(".")
        return literal.isascii() and whole.isdigit() and (not separator or fraction.isdigit())
    if kind == PathConvertorKind.UUID:
        parts = literal.split("-")
        return (
            len(parts) == 5
            and tuple(map(len, parts)) == (8, 4, 4, 4, 12)
            and all(part and all(character in "0123456789abcdefABCDEF" for character in part) for part in parts)
        )
    return False


def matcher_matches_path(matcher: PathMatcherSpec, path: str) -> bool:
    """Return whether a concrete path belongs to a structured route matcher."""
    if not _path_boundaries_match(matcher.path_template, path):
        return False
    path_segments = path.strip("/").split("/") if path != "/" else ()
    path_index = 0
    for segment in matcher.segments:
        if path_index >= len(path_segments):
            return False
        if segment.convertor == PathConvertorKind.PATH:
            return bool(path_segments[path_index:])
        if not _segment_matches(segment, path_segments[path_index]):
            return False
        path_index += 1
    return path_index == len(path_segments)


def _path_boundaries_match(path_template: str, path: str) -> bool:
    """Keep leading and trailing slash behavior identical to the route template."""
    if path_template == "/":
        return path == "/"
    return path.startswith("/") == path_template.startswith("/") and path.endswith("/") == path_template.endswith("/")


def _segment_matches(segment: PathSegmentSpec, concrete: str) -> bool:
    """Match one concrete path segment against a literal or typed parameter."""
    if segment.literal is not None:
        return segment.literal == concrete
    return segment.convertor is not None and _literal_matches(segment.convertor, concrete)


def _segments_overlap(left: PathSegmentSpec, right: PathSegmentSpec) -> bool:
    if left.literal is not None and right.literal is not None:
        return left.literal == right.literal
    if left.literal is not None and right.convertor is not None:
        return _literal_matches(right.convertor, left.literal)
    if right.literal is not None and left.convertor is not None:
        return _literal_matches(left.convertor, right.literal)
    return left.convertor is not None and right.convertor is not None


def matcher_domains_overlap(left: PathMatcherSpec, right: PathMatcherSpec) -> bool:
    left_path_index = next(
        (index for index, segment in enumerate(left.segments) if segment.convertor == PathConvertorKind.PATH),
        None,
    )
    right_path_index = next(
        (index for index, segment in enumerate(right.segments) if segment.convertor == PathConvertorKind.PATH),
        None,
    )
    prefix_length = min(
        left_path_index if left_path_index is not None else len(left.segments),
        right_path_index if right_path_index is not None else len(right.segments),
    )
    if any(not _segments_overlap(left.segments[index], right.segments[index]) for index in range(prefix_length)):
        return False
    if left_path_index is not None or right_path_index is not None:
        return True
    return len(left.segments) == len(right.segments)


def prefixed_path(prefix: str, path: str) -> str:
    if not prefix:
        return path
    return f"{prefix.rstrip('/')}/{path.lstrip('/')}" if path != "/" else prefix


def compose_path_matcher(prefix: str, child: PathMatcherSpec) -> PathMatcherSpec:
    _regex, prefix_format, prefix_convertors = compile_path(prefix)
    child_convertors = {
        segment.parameter: convertor_for(segment.convertor)
        for segment in child.segments
        if segment.parameter is not None and segment.convertor is not None
    }
    duplicate_parameters = prefix_convertors.keys() & child_convertors.keys()
    if duplicate_parameters:
        raise AppException(
            ServerErrorCode.CONFIGURATION_ERROR,
            f"mount and child reuse path parameters: {sorted(duplicate_parameters)}",
        )
    return build_path_matcher(
        prefixed_path(prefix_format, child.path_template),
        {**prefix_convertors, **child_convertors},
    )


def convertor_for(kind: PathConvertorKind) -> object:
    convertors: dict[PathConvertorKind, object] = {
        PathConvertorKind.STRING: StringConvertor(),
        PathConvertorKind.PATH: PathConvertor(),
        PathConvertorKind.INTEGER: IntegerConvertor(),
        PathConvertorKind.FLOAT: FloatConvertor(),
        PathConvertorKind.UUID: UUIDConvertor(),
    }
    return convertors[kind]
