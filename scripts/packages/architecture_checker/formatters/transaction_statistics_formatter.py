"""Transaction and domain model statistics formatters for architecture checker."""

from collections import defaultdict
from pathlib import Path

from rich.console import Console
from rich.table import Table
from rich.text import Text

from scripts.packages.architecture_checker.formatters.scanner_utils import (
    scan_files_for_transactions,
    scan_layer_for_transactions,
)
from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.violations import (
    AnemicDomainModelViolation,
    TransactionPatternViolation,
)


class TransactionStatisticsFormatter:
    """Format transaction and domain model statistics for display."""

    def __init__(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        transaction_violations: list[TransactionPatternViolation],
        anemic_violations: list[AnemicDomainModelViolation],
        anemic_threshold: int,
    ):
        """Initialize transaction statistics formatter."""
        self.project_root = project_root
        self.config = config
        self.transaction_violations = transaction_violations
        self.anemic_violations = anemic_violations
        self.anemic_threshold = anemic_threshold
        self.console = Console()

    def format_transaction_statistics(self) -> str:
        """Format repository transaction pattern statistics table."""
        tx_stats_table = self._build_transaction_table()

        commit_counts, rollback_counts, flush_counts = self._gather_transaction_counts()

        for layer_name in ["UnitOfWork", "Migration/Config", "Repositories", "UseCase", "Presentation", "Domain"]:
            commit_count = commit_counts.get(layer_name, 0)
            rollback_count = rollback_counts.get(layer_name, 0)
            flush_count = flush_counts.get(layer_name, 0)

            status_icon, status_style, commit_display, rollback_display, flush_display = self._render_layer_status(
                layer_name, commit_count, rollback_count, flush_count
            )

            tx_stats_table.add_row(
                layer_name, Text(status_icon, style=status_style), commit_display, rollback_display, flush_display
            )

        with self.console.capture() as capture:
            self.console.print(tx_stats_table)
        return capture.get()

    def format_domain_model_statistics(self) -> str:
        """Format domain model health statistics table."""
        dm_stats_title = "Domain Model Health Statistics"
        dm_stats_table = Table(title=dm_stats_title, show_header=True, header_style="bold cyan")
        dm_stats_table.add_column("Entity", style="cyan", no_wrap=True)
        dm_stats_table.add_column("Status", justify="center")
        dm_stats_table.add_column("Fields/Props", justify="right", style="blue")
        dm_stats_table.add_column("Business Methods", justify="right", style="green")
        dm_stats_table.add_column("Assessment", style="dim")

        if self.anemic_violations:
            anemic_by_file = defaultdict[Path, list[AnemicDomainModelViolation]](list)
            for violation in self.anemic_violations:
                anemic_by_file[violation.file_path].append(violation)

            for file_path in sorted(anemic_by_file.keys()):
                for violation in anemic_by_file[file_path]:
                    status_icon = "❌"
                    status_style = "red"
                    assessment = f"Anemic (threshold: <={self.anemic_threshold})"

                    dm_stats_table.add_row(
                        violation.class_name,
                        Text(status_icon, style=status_style),
                        str(violation.property_count),
                        str(violation.business_method_count),
                        Text(assessment, style="red"),
                    )
        else:
            dm_stats_table.add_row(
                "All entities",
                Text("✅", style="green"),
                "-",
                "-",
                Text("No anemic models detected", style="green"),
            )

        with self.console.capture() as capture:
            self.console.print(dm_stats_table)
        return capture.get()

    def _build_transaction_table(self) -> Table:
        tx_stats_title = "Repository Transaction Pattern Statistics"
        tx_stats_table = Table(title=tx_stats_title, show_header=True, header_style="bold yellow")
        tx_stats_table.add_column("Layer", style="cyan", no_wrap=True)
        tx_stats_table.add_column("Status", justify="center")
        tx_stats_table.add_column("commit()", justify="left")
        tx_stats_table.add_column("rollback()", justify="left")
        tx_stats_table.add_column("flush()", justify="left")
        return tx_stats_table

    def _gather_transaction_counts(self) -> tuple[dict[str, int], dict[str, int], dict[str, int]]:
        commit_counts = defaultdict[str, int](int)
        rollback_counts = defaultdict[str, int](int)
        flush_counts = defaultdict[str, int](int)

        scan_layer_for_transactions(
            self.config.layers.get(LayerType.INFRASTRUCTURE),
            commit_counts,
            rollback_counts,
            flush_counts,
            self.transaction_violations,
        )

        self._scan_non_infra_layer(
            LayerType.USECASE, "UseCase", commit_counts, rollback_counts, flush_counts, record_violations=False
        )
        self._scan_non_infra_layer(
            LayerType.PRESENTATION, "Presentation", commit_counts, rollback_counts, flush_counts, record_violations=True
        )
        self._scan_non_infra_layer(
            LayerType.DOMAIN, "Domain", commit_counts, rollback_counts, flush_counts, record_violations=True
        )
        return commit_counts, rollback_counts, flush_counts

    def _scan_non_infra_layer(
        self,
        layer_type: LayerType,
        category: str,
        commit_counts: dict[str, int],
        rollback_counts: dict[str, int],
        flush_counts: dict[str, int],
        *,
        record_violations: bool,
    ) -> None:
        layer_config = self.config.layers.get(layer_type)
        if layer_config and layer_config.path.exists():
            scan_files_for_transactions(
                layer_config.path,
                category,
                commit_counts,
                rollback_counts,
                flush_counts,
                self.transaction_violations,
                record_violations=record_violations,
            )

    def _render_layer_status(
        self, layer_name: str, commit_count: int, rollback_count: int, flush_count: int
    ) -> tuple[str, str, Text, Text, Text]:
        if layer_name == "Repositories":
            return self._repository_layer_status(commit_count, rollback_count, flush_count)
        if layer_name in ["Presentation", "Domain"]:
            return self._no_transaction_allowed_status(commit_count, rollback_count, flush_count)
        return self._default_status(commit_count, rollback_count, flush_count)

    @staticmethod
    def _repository_layer_status(
        commit_count: int, rollback_count: int, flush_count: int
    ) -> tuple[str, str, Text, Text, Text]:
        has_violation = commit_count > 0 or rollback_count > 0
        status_icon = "❌" if has_violation else "✅"
        status_style = "red" if has_violation else "green"

        commit_display = Text(f"❌({commit_count})", style="red") if commit_count > 0 else Text("🚫", style="red")
        rollback_display = Text(f"❌({rollback_count})", style="red") if rollback_count > 0 else Text("🚫", style="red")
        flush_display = Text(f"✅({flush_count})", style="green") if flush_count > 0 else Text("✅", style="green")
        return status_icon, status_style, commit_display, rollback_display, flush_display

    @staticmethod
    def _no_transaction_allowed_status(
        commit_count: int, rollback_count: int, flush_count: int
    ) -> tuple[str, str, Text, Text, Text]:
        has_violation = commit_count > 0 or rollback_count > 0 or flush_count > 0
        status_icon = "❌" if has_violation else "✅"
        status_style = "red" if has_violation else "green"

        commit_display = Text(f"❌({commit_count})", style="red") if commit_count > 0 else Text("🚫", style="red")
        rollback_display = Text(f"❌({rollback_count})", style="red") if rollback_count > 0 else Text("🚫", style="red")
        flush_display = Text(f"❌({flush_count})", style="red") if flush_count > 0 else Text("🚫", style="red")
        return status_icon, status_style, commit_display, rollback_display, flush_display

    @staticmethod
    def _default_status(commit_count: int, rollback_count: int, flush_count: int) -> tuple[str, str, Text, Text, Text]:
        status_icon = "✅"
        status_style = "green"
        commit_display = Text(f"✅({commit_count})", style="green") if commit_count > 0 else Text("✅", style="green")
        rollback_display = (
            Text(f"✅({rollback_count})", style="green") if rollback_count > 0 else Text("✅", style="green")
        )
        flush_display = Text(f"❌({flush_count})", style="red") if flush_count > 0 else Text("🚫", style="red")
        return status_icon, status_style, commit_display, rollback_display, flush_display
