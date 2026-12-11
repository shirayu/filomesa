"""Failure diagnostics and row outcome contracts for revision scenarios."""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum
from typing import Protocol

from playwright.sync_api import Page

from tests.e2e.multi_tab.revision_scenario_lifecycle import ResourceLifecycleReceipt


class ScenarioFailurePhase(StrEnum):
    SETUP = "setup"
    BODY = "body"
    TEARDOWN = "teardown"


class RevisionRowOutcome(StrEnum):
    FAILED = "failed"
    XFAILED = "xfailed"
    NOT_EXECUTED = "not-executed"


class RevisionRowOutcomeLedger:
    """Keep independently declared row identities visible in diagnostics."""

    def __init__(self, expected_rows: Mapping[str, str]) -> None:
        self._expected_rows = dict(expected_rows)
        self._outcomes = dict.fromkeys(expected_rows, RevisionRowOutcome.NOT_EXECUTED)

    def record(
        self,
        # lint: primitive-type-exempt - pytest node identity, not a domain identifier
        row_id: str,
        outcome: RevisionRowOutcome,
    ) -> None:
        # A diagnostic surface must not raise on its own input: a row missing
        # from the manifest (e.g. a node the wiring forgot to register) is
        # recorded under an "unregistered" scenario label instead of crashing
        # the failure hook that called this from inside pytest_runtest_makereport.
        if row_id not in self._expected_rows:
            self._expected_rows[row_id] = f"unregistered:{row_id}"
        self._outcomes[row_id] = outcome

    def diagnostic(self) -> str:
        rows = ",".join(
            f"{row_id}:{self._expected_rows[row_id]}:{self._outcomes[row_id]}" for row_id in sorted(self._expected_rows)
        )
        return f"row_outcomes={rows or 'none'}"


class _ProviderDiagnostic(Protocol):
    def diagnostic(self) -> str: ...  # pragma: no cover


class _BarrierDiagnostic(Protocol):
    @property
    def phase(self) -> object: ...  # pragma: no cover

    def diagnostic(self) -> str: ...  # pragma: no cover


class _ScenarioContextDiagnostic(Protocol):
    @property
    def tab_b(self) -> Page: ...  # pragma: no cover

    def diagnostic(self) -> str: ...  # pragma: no cover


class RevisionScenarioDiagnostics:
    """Collect bounded setup and cleanup evidence for an E2E failure artifact."""

    def __init__(
        self,
        # lint: primitive-type-exempt - pytest node identity, not a domain identifier
        node_id: str,
    ) -> None:
        self.node_id = node_id
        self.scenario_id: str | None = None
        self.setup_phase: object = "not-started"
        self.setup_failed = False
        self.context: _ScenarioContextDiagnostic | None = None
        self.barrier: _BarrierDiagnostic | None = None
        self.provider: _ProviderDiagnostic | None = None
        self.lifecycle_receipt = ResourceLifecycleReceipt()
        self.failure_phase: ScenarioFailurePhase | None = None
        self.row_outcome: RevisionRowOutcome | None = None
        self.row_ledger: RevisionRowOutcomeLedger | None = None

    def attach_scenario(
        self,
        # lint: primitive-type-exempt - manifest row identity, not a domain identifier
        scenario_id: str,
    ) -> None:
        self.scenario_id = scenario_id

    def mark_setup_phase(self, phase: object) -> None:
        self.setup_phase = phase

    def mark_setup_failed(self) -> None:
        self.setup_failed = True

    def attach_context(self, context: _ScenarioContextDiagnostic) -> None:
        self.context = context

    def attach_barrier(self, barrier: _BarrierDiagnostic) -> None:
        self.barrier = barrier

    def attach_provider(self, provider: _ProviderDiagnostic) -> None:
        self.provider = provider

    def attach_row_ledger(self, ledger: RevisionRowOutcomeLedger) -> None:
        self.row_ledger = ledger

    def record_failure(self, phase: ScenarioFailurePhase, outcome: RevisionRowOutcome) -> None:
        self.failure_phase = phase
        self.row_outcome = outcome

    def record_pytest_outcome(self, phase: str, outcome: str) -> None:
        pytest_phase = {
            "setup": ScenarioFailurePhase.SETUP,
            "call": ScenarioFailurePhase.BODY,
            "teardown": ScenarioFailurePhase.TEARDOWN,
        }
        result = RevisionRowOutcome(outcome)
        self.record_failure(pytest_phase[phase], result)
        if self.row_ledger is not None:
            self.row_ledger.record(self.node_id, result)

    def failure_page(self) -> Page | None:
        if self.context is None or self.context.tab_b.is_closed():
            return None
        return self.context.tab_b

    def diagnostic(self) -> str:
        parts = [
            f"test_node={self.node_id}",
            f"scenario={self.scenario_id or 'unknown'}",
            f"setup_phase={self.setup_phase}",
            f"setup_failed={str(self.setup_failed).lower()}",
            f"failure_phase={self.failure_phase or 'none'}",
            f"row_outcome={self.row_outcome or 'none'}",
            f"barrier_phase={self.barrier.phase if self.barrier is not None else 'not-created'}",
            self.lifecycle_receipt.diagnostic(),
        ]
        if self.context is not None:
            parts.append(self.context.diagnostic())
        if self.barrier is not None:
            parts.append(self.barrier.diagnostic())
        if self.provider is not None and self.context is None:
            diagnostic = getattr(self.provider, "diagnostic", None)
            if callable(diagnostic):
                result = diagnostic()
                if isinstance(result, str):
                    parts.append(result)
        if self.row_ledger is not None:
            parts.append(self.row_ledger.diagnostic())
        return " ".join(parts)


__all__ = [
    "RevisionRowOutcome",
    "RevisionRowOutcomeLedger",
    "RevisionScenarioDiagnostics",
    "ScenarioFailurePhase",
]
