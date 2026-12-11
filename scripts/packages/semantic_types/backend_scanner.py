"""AST scanner for Python semantic identifier candidates."""

import ast
from pathlib import Path
from typing import Any

from scripts.packages.semantic_types.backend_annotations import (
    contains_primitive,
    contains_type,
    direct_annotation_type,
    explicit_semantic_annotation_type,
)
from scripts.packages.semantic_types.backend_candidates import (
    BLOCKING_PREFIXES,
    EXEMPTION_PREFIX,
    CandidateVisitor,
    annotation_text,
    classification,
    is_annotated_type_alias,
    is_byte_size_name,
    is_candidate_name,
    target_names,
    valid_exemption_reason,
)
from scripts.packages.semantic_types.backend_comments import comment_lines
from scripts.packages.semantic_types.backend_paths import (
    is_test_case_module,
    iter_backend_check_files,
)
from scripts.packages.semantic_types.brand_map import BrandMapCollector
from scripts.packages.semantic_types.models import SemanticTypesPolicy

BYTE_SIZE_FORMATTER_FILE = "filomesa/domain/value_objects/identifiers.py"
BYTE_SIZE_CONVERSION_FACTORS = {1000, 1024}
INVALID_EXEMPTION_MESSAGE = "semantic identifier exemption reason is missing, too short, or contains a placeholder term"


def scan_backend(root: Path, policy: SemanticTypesPolicy) -> list[dict[str, Any]]:
    candidates: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        visitor = CandidateVisitor(path.as_posix(), policy)
        visitor.visit(ast.parse(source, filename=str(path)))
        candidates.extend(visitor.items)
    return candidates


def collect_backend_exemption_inventory(root: Path, policy: SemanticTypesPolicy) -> list[dict[str, Any]]:
    """Return candidate metadata for reasoned exemptions without enforcing a baseline."""
    sources: dict[str, list[str]] = {}
    inventory: list[dict[str, Any]] = []
    for candidate in scan_backend(root, policy):
        file: str = candidate["file"]
        lines: list[str] = sources.setdefault(file, Path(file).read_text(encoding="utf-8").splitlines())
        declaration_line: int = candidate["line"]
        if declaration_line < 2 or EXEMPTION_PREFIX not in lines[declaration_line - 2]:
            continue
        reason: str = lines[declaration_line - 2].split(EXEMPTION_PREFIX, 1)[1].strip()
        relative = Path(file).relative_to(root).as_posix()
        inventory.append(
            {
                **candidate,
                "file": relative,
                "language": "python",
                "line": declaration_line - 1,
                "module": Path(relative).parent.as_posix(),
                "reason": reason,
                "reason_valid": valid_exemption_reason(reason, policy),
            }
        )
    return inventory


def check_backend(root: Path, policy: SemanticTypesPolicy, *, validate_context_usage: bool = False) -> list[str]:
    """Return blocking semantic-ID diagnostics for backend code and boundary stubs."""
    issues: list[str] = []
    used_contexts: set[str] = set()
    for path in iter_backend_check_files(root):
        source = path.read_text(encoding="utf-8")
        relative = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        visitor = BlockingVisitor(relative, source, policy)
        visitor.visit(ast.parse(source, filename=str(path)))
        visitor.finalize()
        used_contexts.update(visitor.used_contexts)
        issues.extend(visitor.issues)
    if validate_context_usage:
        configured_contexts = {
            f"{item.kind}:{','.join(sorted(item.names))}" for item in policy.backend_structured_contexts
        }
        for context in sorted(configured_contexts - used_contexts):
            issues.append(f"config/policy/semantic-types.json:1:1: SEMTYP005 unused backend context {context}")
    return issues


def collect_brand_map(root: Path, policy: SemanticTypesPolicy) -> dict[str, str]:
    collector = BrandMapCollector(policy)
    scan_root = root / "filomesa" if (root / "filomesa").is_dir() else root
    for path in sorted(scan_root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        source = path.read_text(encoding="utf-8")
        relative = path.relative_to(root).as_posix() if path.is_relative_to(root) else path.as_posix()
        visitor = BlockingVisitor(relative, source, policy, collector)
        visitor.visit(ast.parse(source, filename=str(path)))
        visitor.finalize()
    collector.resolve_inheritance()
    return collector.declarations


class BlockingVisitor(ast.NodeVisitor):
    def __init__(
        self,
        file: str,
        source: str,
        policy: SemanticTypesPolicy,
        collector: BrandMapCollector | None = None,
    ) -> None:
        self.file = file
        self.lines = source.splitlines()
        self.policy = policy
        self.collector = collector
        self.enforce_declarations = not is_test_case_module(file)
        self.issues: list[str] = []
        self.imports: dict[str, str] = {}
        self.pydantic_bases = {"BaseModel"}
        self.pydantic_models: set[str] = set()
        self.in_pydantic_model = False
        self.classes: list[str] = []
        self.class_function_depths: list[int] = []
        self.functions: list[str] = []
        self.fastapi_endpoints: list[bool] = []
        self.used_contexts: set[str] = set()
        self.used_exemptions: set[int] = set()
        self.allowed_classes = {item.exact for item in policy.backend_allowed_contexts if item.kind == "class"}
        self.allowed_functions = {item.exact for item in policy.backend_allowed_contexts if item.kind == "function"}
        self.exemptions = self._find_exemptions() if self.enforce_declarations else {}

    def _find_exemptions(self) -> dict[int, str]:
        exemptions: dict[int, str] = {}
        for line_number, line in comment_lines(self.lines).items():
            if EXEMPTION_PREFIX not in line:
                continue
            reason = line.split(EXEMPTION_PREFIX, 1)[1].strip()
            if not valid_exemption_reason(reason, self.policy):
                self._issue(line_number, "SEMTYP004", INVALID_EXEMPTION_MESSAGE)
            else:
                exemptions[line_number + 1] = reason
        return exemptions

    def _issue(self, line: int, code: str, message: str) -> None:
        self.issues.append(f"{self.file}:{line}:1: {code} {message}")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports[alias.asname or alias.name] = alias.name

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            self.imports[alias.asname or alias.name] = alias.name
            if node.module == "pydantic" and alias.name == "BaseModel":
                self.pydantic_bases.add(alias.asname or alias.name)
            if node.module == "openai.types" and alias.name == "Model":
                self.pydantic_bases.add(alias.asname or alias.name)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        is_pydantic = any(self._is_pydantic_base(base) for base in node.bases)
        if is_pydantic:
            self.pydantic_models.add(node.name)
        if self.collector is not None:
            for base in node.bases:
                base_name = self._name(base)
                if base_name:
                    self.collector.record_inheritance(node.name, base_name)
        previous = self.in_pydantic_model
        self.in_pydantic_model = is_pydantic
        self.classes.append(node.name)
        self.class_function_depths.append(len(self.functions))
        self.generic_visit(node)
        self.class_function_depths.pop()
        self.classes.pop()
        self.in_pydantic_model = previous

    def _is_pydantic_base(self, base: ast.AST) -> bool:
        name = self._name(base)
        if name in self.pydantic_bases | self.pydantic_models:
            return True
        if isinstance(base, ast.Attribute) and base.attr == "BaseModel":
            return self.imports.get(self._name(base.value)) == "pydantic"
        return False

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self.functions.append(node.name)
        self.fastapi_endpoints.append(self._is_fastapi_endpoint(node))
        if self.enforce_declarations:
            self._check_arguments(node.args)
        for statement in node.body:
            self.visit(statement)
        self.functions.pop()
        self.fastapi_endpoints.pop()

    visit_FunctionDef = _visit_function  # noqa: N815 - ast API
    visit_AsyncFunctionDef = _visit_function  # noqa: N815 - ast API

    def _check_arguments(self, arguments: ast.arguments) -> None:
        values = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
        if arguments.vararg:
            values.append(arguments.vararg)
        if arguments.kwarg:
            values.append(arguments.kwarg)
        for argument in values:
            self._check_declaration(argument.arg, argument.annotation, argument.lineno, "parameter")

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if not self.enforce_declarations:
            if node.value:
                self.visit(node.value)
            return
        declaration_kind = (
            "property" if self.classes and len(self.functions) == self.class_function_depths[-1] else "variable"
        )
        for name in target_names(node.target):
            self._check_declaration(name, node.annotation, node.lineno, declaration_kind)
        if node.value:
            self.visit(node.value)

    def visit_Assign(self, node: ast.Assign) -> None:
        if is_annotated_type_alias(node):
            return
        if not self.enforce_declarations:
            self.visit(node.value)
            return
        for target in node.targets:
            for name in target_names(target):
                if is_candidate_name(name, self.policy):
                    self._check_declaration(name, None, node.lineno, "variable")
        self.visit(node.value)

    def visit_BinOp(self, node: ast.BinOp) -> None:
        if self.file != BYTE_SIZE_FORMATTER_FILE and isinstance(node.op, (ast.Mult, ast.Div, ast.FloorDiv)):
            operands = (node.left, node.right)
            has_byte_size_operand = any(
                isinstance(o, ast.Name) and is_byte_size_name(o.id, self.policy) for o in operands
            )
            has_conversion_literal = any(
                isinstance(o, ast.Constant) and isinstance(o.value, int) and o.value in BYTE_SIZE_CONVERSION_FACTORS
                for o in operands
            )
            if has_byte_size_operand and has_conversion_literal:
                msg = "ByteSize values must convert via format_byte_size(), not raw 1024/1000 arithmetic"
                self._issue(node.lineno, "SEMTYP006", msg)
        self.generic_visit(node)

    def _check_declaration(self, name: str, annotation: ast.AST | None, line: int, declaration_kind: str) -> None:
        if self._record_explicit_semantic_annotation(name, declaration_kind, annotation):
            return
        if not is_candidate_name(name, self.policy):
            if (self.in_pydantic_model and declaration_kind == "property") or (
                declaration_kind == "parameter" and self.fastapi_endpoints and self.fastapi_endpoints[-1]
            ):
                self._record_direct_annotation_brand(name, declaration_kind, annotation)
            return
        if (self.classes and self.classes[-1] in self.allowed_classes) or (
            self.functions and self.functions[-1] in self.allowed_functions
        ):
            return
        if declaration_kind == "parameter" and self.fastapi_endpoints and self.fastapi_endpoints[-1]:
            for context in self.policy.backend_structured_contexts:
                if context.kind == "fastapi_route_parameter" and name in context.names:
                    self._record_annotation_brand(name, declaration_kind, annotation)
                    self.used_contexts.add(f"{context.kind}:{','.join(sorted(context.names))}")
                    return
        expected = next(
            (
                item.python_type
                for item in self.policy.identifiers
                if item.applies_to_backend and item.matches_name(name)
            ),
            None,
        )
        primitive = contains_primitive(annotation, self.imports, self._name)
        if name == "id":
            self._check_id_declaration(annotation, line, declaration_kind, primitive)
            return
        if expected:
            if annotation is None or contains_type(annotation, expected, self.imports, self._name):
                self._record_brand(name, declaration_kind, expected)
                return
            if self._consume_exemption(line):
                return
            code = "SEMTYP002" if self.file.startswith(BLOCKING_PREFIXES) else "SEMTYP001"
            self._issue(line, code, f'identifier "{name}" must use {expected}, not {annotation_text(annotation)}')
            return
        if classification(name, self.policy) == "external":
            return
        if annotation is not None and not primitive:
            return
        if self._consume_exemption(line):
            return
        self._issue(line, "SEMTYP001", f'unknown primitive identifier "{name}" requires policy or exemption')

    def _check_id_declaration(
        self, annotation: ast.AST | None, line: int, declaration_kind: str, primitive: bool
    ) -> None:
        if not (self.in_pydantic_model and declaration_kind == "property"):
            return
        if primitive:
            if not self._consume_exemption(line):
                self._issue(line, "SEMTYP001", 'Pydantic field "id" must use a semantic identifier type')
            return
        self._record_id_brand(annotation)

    def _record_brand(self, name: str, declaration_kind: str, python_type: str) -> None:
        if self.collector is None:
            return
        if declaration_kind == "property" and self.classes:
            self.collector.record_property(self.classes[-1], name, python_type)
        elif declaration_kind == "parameter" and self.fastapi_endpoints and self.fastapi_endpoints[-1]:
            self.collector.record_parameter(self.functions[-1], name, python_type)

    def _record_id_brand(self, annotation: ast.AST | None) -> None:
        if self.collector is None or annotation is None or not self.classes:
            return
        known_python_types = {str(item.python_type) for item in self.policy.identifiers}
        python_type = next(
            (t for t in known_python_types if contains_type(annotation, t, self.imports, self._name)), None
        )
        if python_type is not None:
            self.collector.record_property(self.classes[-1], "id", python_type)

    def _record_annotation_brand(self, name: str, declaration_kind: str, annotation: ast.AST | None) -> None:
        if self.collector is None or annotation is None:
            return
        known_python_types = {str(item.python_type) for item in self.policy.identifiers}
        python_type = next(
            (t for t in known_python_types if contains_type(annotation, t, self.imports, self._name)), None
        )
        if python_type is not None:
            self._record_brand(name, declaration_kind, python_type)

    def _record_direct_annotation_brand(self, name: str, declaration_kind: str, annotation: ast.AST | None) -> None:
        if self.collector is None or annotation is None:
            return
        known_python_types = {str(item.python_type) for item in self.policy.identifiers}
        python_type = direct_annotation_type(annotation, self._name)
        if python_type is not None and python_type in known_python_types:
            self._record_brand(name, declaration_kind, python_type)

    def _record_explicit_semantic_annotation(
        self, name: str, declaration_kind: str, annotation: ast.AST | None
    ) -> bool:
        if annotation is None:
            return False
        in_route_parameter = declaration_kind == "parameter" and self.fastapi_endpoints and self.fastapi_endpoints[-1]
        if not (self.in_pydantic_model and declaration_kind == "property" or in_route_parameter):
            return False
        known_python_types = {str(item.python_type) for item in self.policy.identifiers}
        python_type = explicit_semantic_annotation_type(annotation, known_python_types, self.imports, self._name)
        if python_type is None:
            return False
        self._record_brand(name, declaration_kind, python_type)
        return True

    def _consume_exemption(self, line: int) -> bool:
        if line not in self.exemptions:
            return False
        self.used_exemptions.add(line - 1)
        return True

    def _name(self, node: ast.AST) -> str:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return f"{self._name(node.value)}.{node.attr}"
        return ""

    def _is_fastapi_endpoint(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
        methods = {"delete", "get", "head", "options", "patch", "post", "put"}
        return any(
            isinstance(decorator, ast.Call)
            and isinstance(decorator.func, ast.Attribute)
            and decorator.func.attr in methods
            and self._name(decorator.func.value).endswith("router")
            for decorator in node.decorator_list
        )

    def finalize(self) -> None:
        for declaration_line in self.exemptions:
            exemption_line = declaration_line - 1
            if exemption_line not in self.used_exemptions:
                self._issue(exemption_line, "SEMTYP004", "unused or misplaced semantic identifier exemption")
