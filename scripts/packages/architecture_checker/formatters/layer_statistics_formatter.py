"""Layer statistics formatters for architecture checker."""

from collections.abc import Callable
from pathlib import Path
from typing import Any

from rich.console import Console
from rich.table import Table
from rich.text import Text

from scripts.packages.architecture_checker.models.config import ArchitectureConfig
from scripts.packages.architecture_checker.models.enums import LayerType
from scripts.packages.architecture_checker.models.statistics import LayerStatistics


class LayerStatisticsFormatter:
    """Format layer statistics for display."""

    def __init__(
        self,
        project_root: Path,
        config: ArchitectureConfig,
        test_config: ArchitectureConfig | None,
        layer_stats: dict[LayerType, LayerStatistics],
        test_layer_stats: dict[LayerType, LayerStatistics],
    ):
        self.project_root = project_root
        self.config = config
        self.test_config = test_config
        self.layer_stats = layer_stats
        self.test_layer_stats = test_layer_stats
        self.console = Console()

    def format_main_statistics(self) -> str:
        """Format main code layer statistics table."""
        title = f"Main Code Layer Statistics - {self.config.backend_root.name} ({self.config.package_name})"
        table = self._create_base_table(title, "bold magenta")
        all_layers = self.get_all_layers()
        self._add_dependency_columns(table, all_layers)

        for row in self._build_rows(
            self.get_ordered_layers(),
            self.layer_stats,
            self.config.layers,
            all_layers,
            lambda layer: layer.value,
        ):
            table.add_row(*row)

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def format_test_statistics(self) -> str:
        """Format test code layer statistics table."""
        if not self.test_config or not self.test_layer_stats:
            return ""

        title = f"Test Code Layer Statistics - {self.test_config.backend_root.name}/unit"
        table = self._create_base_table(title, "bold blue", layer_label="Test Layer")
        all_layers = self.get_all_layers()
        self._add_dependency_columns(table, all_layers)

        for row in self._build_rows(
            self._get_test_ordered_layers(),
            self.test_layer_stats,
            self.test_config.layers,
            all_layers,
            lambda layer: f"test/{layer.value}",
        ):
            table.add_row(*row)

        with self.console.capture() as capture:
            self.console.print(table)
        return capture.get()

    def get_all_layers(self) -> list[LayerType]:
        """Get all layer types for table columns."""
        all_layers = [LayerType.DOMAIN, LayerType.USECASE, LayerType.INFRASTRUCTURE]
        if LayerType.APPLICATION in self.config.layers:
            all_layers.append(LayerType.APPLICATION)
        all_layers.extend([LayerType.PRESENTATION, LayerType.STANDARD_LIBRARY, LayerType.EXTERNAL])
        return all_layers

    def get_ordered_layers(self) -> list[LayerType]:
        """Get ordered layers for display."""
        layer_order = [LayerType.DOMAIN, LayerType.USECASE, LayerType.INFRASTRUCTURE]
        if LayerType.APPLICATION in self.config.layers:
            layer_order.append(LayerType.APPLICATION)
        layer_order.append(LayerType.PRESENTATION)
        return [layer for layer in layer_order if layer in self.config.layers]

    def _create_base_table(self, title: str, header_style: str, layer_label: str = "Layer") -> Table:
        table = Table(title=title, show_header=True, header_style=header_style)
        table.add_column(layer_label, style="cyan", no_wrap=True)
        table.add_column("Status", justify="center")
        table.add_column("Files", justify="right", style="green")
        table.add_column("LOC", justify="right", style="blue")
        table.add_column("Violations", justify="right", style="red")
        return table

    @staticmethod
    def _add_dependency_columns(table: Table, all_layers: list[LayerType]) -> None:
        for layer in all_layers:
            if layer == LayerType.STANDARD_LIBRARY:
                table.add_column("Std Lib", justify="left", style="dim")
            elif layer == LayerType.EXTERNAL:
                table.add_column("3rd Party", justify="left", style="dim")
            else:
                table.add_column(layer.value.capitalize(), justify="left", style="dim")

    def _build_rows(
        self,
        ordered_layers: list[LayerType],
        stats_map: dict[LayerType, LayerStatistics],
        layer_configs: dict[LayerType, Any],
        all_layers: list[LayerType],
        layer_label_builder: Callable[[LayerType], str],
    ) -> list[list[Any]]:
        rows: list[list[Any]] = []
        for layer_type in ordered_layers:
            stats = stats_map[layer_type]
            status_icon = "✅" if stats.violations == 0 else "❌"
            status_style = "green" if stats.violations == 0 else "red"

            row: list[Any] = [
                layer_label_builder(layer_type),
                Text(status_icon, style=status_style),
                str(stats.files),
                str(stats.lines_of_code),
                str(stats.violations),
            ]

            allowed_deps = set(
                layer_configs[layer_type].allowed_dependencies + [LayerType.EXTERNAL, LayerType.STANDARD_LIBRARY]
            )
            for dep_layer in all_layers:
                row.append(self._format_dependency_cell(stats, dep_layer, allowed_deps))

            rows.append(row)
        return rows

    @staticmethod
    def _format_dependency_cell(stats: LayerStatistics, dep_layer: LayerType, allowed_deps: set[LayerType]) -> Text:
        dep_count: int = getattr(stats.dependencies, dep_layer.value, 0)
        if dep_layer in allowed_deps:
            return Text(f"✅({dep_count})", style="green") if dep_count > 0 else Text("✅", style="green")
        return Text(f"❌({dep_count})", style="red") if dep_count > 0 else Text("🚫", style="red")

    def _get_test_ordered_layers(self) -> list[LayerType]:
        if not self.test_config:
            return []
        layer_order = [LayerType.DOMAIN, LayerType.USECASE, LayerType.INFRASTRUCTURE]
        if LayerType.APPLICATION in self.test_config.layers:
            layer_order.append(LayerType.APPLICATION)
        layer_order.append(LayerType.PRESENTATION)
        return [layer for layer in layer_order if layer in self.test_config.layers]
