"""Typed doubles used by FileChecker tests."""

from __future__ import annotations

from typing import Any

from scripts.packages.architecture_checker.checkers.dependency_checker import DependencyChecker
from scripts.packages.architecture_checker.checkers.interface_segregation_checker import InterfaceSegregationChecker
from scripts.packages.architecture_checker.checkers.transaction_checker import TransactionPatternChecker
from scripts.packages.architecture_checker.models.enums import LayerType
from tests.factories import make_typed_double


class _DummyDependencyChecker:
    def is_violation(self, _from: LayerType, to_layer: LayerType) -> bool:
        return to_layer == LayerType.EXTERNAL


class DummyChecker:
    def __init__(self) -> None:
        self.called = False
        self._violations: list[Any] = []

    def check_file(self, *_args: object, **_kwargs: object) -> None:
        self.called = True

    def get_violations(self) -> list[Any]:
        return self._violations


class DummyTransactionChecker(DummyChecker):
    def check_usecase_uow_usage(self, *_args: object, **_kwargs: object) -> None:
        self.called = True


class DummyRaiseChecker(DummyChecker):
    def check_file(self, *_args: object, **_kwargs: object) -> None:
        self.called = True


class DummyInterfaceSegregationChecker(DummyChecker, InterfaceSegregationChecker):
    pass


def dependency_checker() -> DependencyChecker:
    return make_typed_double(DependencyChecker, is_violation=_DummyDependencyChecker().is_violation)


def checker_double[CheckerT](spec: type[CheckerT], dummy: DummyChecker) -> CheckerT:
    return make_typed_double(spec, check_file=dummy.check_file, get_violations=dummy.get_violations)


def typed_transaction_checker(dummy: DummyTransactionChecker | None = None) -> TransactionPatternChecker:
    source = dummy or DummyTransactionChecker()
    return make_typed_double(
        TransactionPatternChecker,
        check_file=source.check_file,
        check_usecase_uow_usage=source.check_usecase_uow_usage,
        get_violations=source.get_violations,
    )
