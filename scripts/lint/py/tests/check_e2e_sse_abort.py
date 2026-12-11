"""Check that every SSE endpoint is aborted in the e2e page fixture.

A Playwright test that calls ``wait_for_load_state("networkidle")`` will hang
indefinitely if any SSE (text/event-stream) endpoint keeps a connection open.
The e2e conftest.py must ``page.route("<pattern>", abort)`` for every SSE
endpoint so networkidle can fire.

Detection strategy
------------------
1. Scan ``filomesa/presentation/api/*.py`` with AST for functions that return
   ``StreamingResponse(..., media_type="text/event-stream")``.  Extract the
   route path from the ``@router.<method>("<path>")`` decorator immediately
   above the function.

2. Scan ``tests/e2e/conftest.py`` for ``page.route("<glob>", ...)`` calls whose
   handler name contains ``abort`` (or whose body calls ``route.abort()``).
   Collect the glob patterns.

3. Report any SSE route path not covered by at least one abort glob.

A route path is "covered" if the glob pattern, when applied as a ``fnmatch``-
style match against the path (ignoring leading ``**``), matches the path.
Lines carrying ``# lint: allow-e2e-sse-no-abort - <reason>`` are excluded.
"""

from __future__ import annotations

import ast
import fnmatch
import re
import sys
from pathlib import Path

from pydantic import BaseModel

from scripts.packages.test_quality.exemption import line_allows_rule, parse_python_exemption

API_DIR = Path("filomesa/presentation/api")
E2E_CONFTEST = Path("tests/e2e/conftest.py")
CONSTANTS_FILE = Path("filomesa/presentation/constants.py")


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


class SseRoute(BaseModel):
    path: str
    file: Path
    line: int


class AbortPattern(BaseModel):
    glob: str
    line: int


# ---------------------------------------------------------------------------
# Helper – resolve APIRoute constants from constants.py
# ---------------------------------------------------------------------------


def load_api_route_constants(constants_file: Path) -> dict[str, str]:
    """Parse constants.py and return a mapping of attribute name -> string value
    for members of the APIRoute class (or any StrEnum-like class)."""
    if not constants_file.exists():
        return {}

    source = constants_file.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(constants_file))
    mapping: dict[str, str] = {}

    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for item in node.body:
            if not isinstance(item, ast.Assign):
                continue
            for target in item.targets:
                if not isinstance(target, ast.Name):
                    continue
                val = _extract_string(item.value)
                if val is not None:
                    # Store as ClassName.AttrName and plain AttrName
                    mapping[f"{node.name}.{target.id}"] = val
                    mapping[target.id] = val

    return mapping


# ---------------------------------------------------------------------------
# Step 1 – collect SSE routes from presentation API files
# ---------------------------------------------------------------------------


def _extract_string(node: ast.expr) -> str | None:
    """Return the string value of a Constant node, or None."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def _is_streaming_response_call(node: ast.expr) -> bool:
    """Return True if node looks like StreamingResponse(...)."""
    if not isinstance(node, ast.Call):
        return False
    func = node.func
    if isinstance(func, ast.Name):
        return func.id == "StreamingResponse"
    if isinstance(func, ast.Attribute):
        return func.attr == "StreamingResponse"
    return False


def _has_event_stream_media_type(call: ast.Call) -> bool:
    """Return True if the call has media_type="text/event-stream"."""
    for kw in call.keywords:
        if kw.arg == "media_type":
            val = _extract_string(kw.value)
            if val == "text/event-stream":
                return True
    return False


def _returns_sse(func: ast.AsyncFunctionDef | ast.FunctionDef, source_lines: list[str]) -> bool:
    """Return True if any return statement in func yields a SSE StreamingResponse."""
    for node in ast.walk(func):
        if not isinstance(node, ast.Return) or node.value is None:
            continue
        val = node.value
        # Direct: return StreamingResponse(...)
        if isinstance(val, ast.Call) and _is_streaming_response_call(val) and _has_event_stream_media_type(val):
            return True
    return False


def _resolve_attr(node: ast.expr, constants: dict[str, str]) -> str | None:
    """Try to resolve a node to a string via constants map."""
    # Direct string
    val = _extract_string(node)
    if val is not None:
        return val
    # Plain name: SOME_CONSTANT
    if isinstance(node, ast.Name) and node.id in constants:
        return constants[node.id]
    # SomeClass.ATTR_NAME
    if isinstance(node, ast.Attribute):
        key = f"{ast.unparse(node.value)}.{node.attr}"
        if key in constants:
            return constants[key]
        if node.attr in constants:
            return constants[node.attr]
    return None


def _router_path_from_decorator(decorator: ast.expr, constants: dict[str, str]) -> str | None:
    """Extract the route path string from a @router.get("/path") decorator."""
    if not isinstance(decorator, ast.Call):
        return None
    # First positional arg is the path
    if decorator.args:
        val = _resolve_attr(decorator.args[0], constants)
        if val:
            return val
    # Sometimes passed as keyword ``path=``
    for kw in decorator.keywords:
        if kw.arg in ("path", None):
            val = _resolve_attr(kw.value, constants)
            if val:
                return val
    return None


def _router_prefix(tree: ast.Module, constants: dict[str, str]) -> str:
    """Extract the prefix from ``router = APIRouter(prefix=...)`` at module level."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if not (isinstance(target, ast.Name) and target.id == "router"):
                continue
            if not isinstance(node.value, ast.Call):
                continue
            for kw in node.value.keywords:
                if kw.arg == "prefix":
                    val = _resolve_attr(kw.value, constants)
                    if val:
                        return val
    return ""


def collect_sse_routes(api_dir: Path, constants: dict[str, str]) -> list[SseRoute]:
    routes: list[SseRoute] = []

    for py_file in sorted(api_dir.glob("*.py")):
        source = py_file.read_text(encoding="utf-8")
        source_lines = source.splitlines()

        # Quick pre-filter: skip files without SSE
        if "text/event-stream" not in source:
            continue

        tree = ast.parse(source, filename=str(py_file))
        prefix = _router_prefix(tree, constants)

        for node in ast.walk(tree):
            if not isinstance(node, ast.AsyncFunctionDef | ast.FunctionDef):
                continue
            if not node.decorator_list:
                continue
            if not _returns_sse(node, source_lines):
                continue

            # Check for a reasoned lint annotation on the def line.
            def_line = source_lines[node.lineno - 1] if node.lineno <= len(source_lines) else ""
            if line_allows_rule(parse_python_exemption(def_line), "allow-e2e-sse-no-abort"):
                continue

            for decorator in node.decorator_list:
                path = _router_path_from_decorator(decorator, constants)
                if path:
                    full_path = prefix + path
                    routes.append(SseRoute(path=full_path, file=py_file, line=node.lineno))
                    break

    return routes


# ---------------------------------------------------------------------------
# Step 2 – collect abort glob patterns from e2e conftest
# ---------------------------------------------------------------------------

# regex: justified - extracts the glob string literal argument from a `page.route("...", ...)` call
_ROUTE_CALL_RE = re.compile(r'page\.route\(\s*(["\'])(.+?)\1')


def _handler_aborts(handler_name: str, tree: ast.Module) -> bool:
    """Return True if the handler function contains route.abort()."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        if node.name != handler_name:
            continue
        for child in ast.walk(node):
            if not isinstance(child, ast.Call):
                continue
            func = child.func
            if isinstance(func, ast.Attribute) and func.attr == "abort":
                return True
    return False


def _lambda_aborts(node: ast.Lambda) -> bool:
    """Return True if a lambda body contains a .abort() call."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            f = child.func
            if isinstance(f, ast.Attribute) and f.attr == "abort":
                return True
    return False


def _route_call_aborts(node: ast.Call, tree: ast.Module) -> bool:
    """Return True if the handler of a page.route(...) call performs abort."""
    if len(node.args) >= 2:
        handler_arg = node.args[1]
        if isinstance(handler_arg, ast.Name):
            return _handler_aborts(handler_arg.id, tree)
        if isinstance(handler_arg, ast.Lambda):
            return _lambda_aborts(handler_arg)
    for kw in node.keywords:
        if kw.arg == "handler" and isinstance(kw.value, ast.Name):
            return _handler_aborts(kw.value.id, tree)
    return False


def collect_abort_patterns(conftest: Path) -> list[AbortPattern]:
    if not conftest.exists():
        return []

    source = conftest.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(conftest))
    patterns: list[AbortPattern] = []

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if not (isinstance(func, ast.Attribute) and func.attr == "route"):
            continue
        if not node.args:
            continue
        glob_val = _extract_string(node.args[0])
        if glob_val and _route_call_aborts(node, tree):
            patterns.append(AbortPattern(glob=glob_val, line=node.lineno))

    return patterns


# ---------------------------------------------------------------------------
# Step 3 – matching
# ---------------------------------------------------------------------------


def _glob_matches(glob: str, path: str) -> bool:
    """Return True if glob covers path (URL path segment only)."""
    # Strip leading ** prefix for matching against plain paths
    # regex: justified - strips a leading run of `*` glob wildcards before fnmatch comparison
    pattern = re.sub(r"^\*+", "", glob)
    return fnmatch.fnmatch(path, pattern) or path.endswith(pattern)


def find_uncovered_routes(routes: list[SseRoute], patterns: list[AbortPattern]) -> list[SseRoute]:
    uncovered: list[SseRoute] = []
    for route in routes:
        if not any(_glob_matches(p.glob, route.path) for p in patterns):
            uncovered.append(route)
    return uncovered


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def run_check() -> list[str]:
    constants = load_api_route_constants(CONSTANTS_FILE)
    routes = collect_sse_routes(API_DIR, constants)
    patterns = collect_abort_patterns(E2E_CONFTEST)
    uncovered = find_uncovered_routes(routes, patterns)

    issues: list[str] = []
    for route in uncovered:
        rel = route.file.relative_to(Path(".")) if route.file.is_relative_to(Path(".")) else route.file
        issues.append(
            f"{rel}:{route.line}: SSE endpoint '{route.path}' is not aborted in "
            f"{E2E_CONFTEST} — add page.route('**{route.path}', abort) to the "
            f"page fixture, or annotate the endpoint with "
            f"# lint: allow-e2e-sse-no-abort - <reason>"
        )
    return issues


if __name__ == "__main__":
    issues = run_check()
    if issues:
        for issue in issues:
            print(issue, file=sys.stderr)
        sys.exit(1)
    print("✅ All SSE endpoints are aborted in e2e page fixture.")
