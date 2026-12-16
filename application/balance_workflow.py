from __future__ import annotations

from pathlib import Path
from typing import Any

from application.artifact_publisher import StagedArtifact
from application.balance_console import (
    print_global_optimization,
    print_mode,
    print_objective_breakdown,
    print_players_debug,
    print_report_path,
    print_result,
    print_team_debug,
)
from application.balance_validation import validate_players, validate_result
from application.balancing_application import BalancingApplication
from application.balancing_request import BalancingRequest
from application.results.base_report_result import BaseReportResult
from application.results.global_report_result import GlobalReportResult
from configuration.application_config import ApplicationConfig
from configuration.reporting_factory import create_reporting_components
from importers.balance_source import resolve_players_file
from importers.csstats_importer import CssStatsImporter


def create_run_metadata(
    players_file: Path, config: ApplicationConfig
) -> dict[str, Any]:
    """Bootstrap metadata; the result supplies the detected report mode."""
    return {
        "event_name": config.event.name,
        "source_file": str(players_file),
        "number_of_teams": config.event.number_of_teams,
        "team_size": config.event.team_size,
        "expected_player_count": config.event.expected_player_count,
        "source": "FACEIT" if config.faceit.run_import else "CSV",
    }


class BalanceWorkflow:
    """Run one configured balance and publish its reports."""

    def __init__(self, artifact: StagedArtifact | None = None, *, legacy_console: bool = False, console: bool = True):
        self.console = console
        self.artifact = artifact
        self.legacy_console = legacy_console

    def run(self, config: ApplicationConfig) -> BaseReportResult:
        players_file = resolve_players_file(config)
        players = CssStatsImporter(
            strict=config.event.importer_strict, operator_input=self.artifact is not None
        ).load(players_file)
        validate_players(players, config.event.expected_player_count)
        return self.run_players(config, players_file, players)

    def run_players(self, config, players_file, players):
        """Balance validated players from this run's import."""
        if self.console and config.debug_players:
            print_players_debug(players)

        request = BalancingRequest(
            players=players,
            number_of_teams=config.event.number_of_teams,
            optimization_mode=config.optimization_mode,
            title=config.event.report_title,
            metadata=create_run_metadata(players_file, config),
        )
        application = BalancingApplication(config)
        result = application.run(request)
        validate_result(result, players, config)
        # Mode is determined by the application, never by bootstrap.
        result.metadata["mode"] = result.mode.value
        if self.console:
            print_mode(result.mode, config)
        if self.console and config.debug_final_teams:
            if result.evaluation_only:
                debug_title = "EQUIPOS PREASIGNADOS EVALUADOS"
            elif isinstance(result, GlobalReportResult):
                debug_title = "EQUIPOS GLOBAL"
                if self.legacy_console or result.optimality_proven:
                    debug_title = "EQUIPOS ÓPTIMOS GLOBAL"
            else:
                debug_title = "EQUIPOS OPTIMIZADOS"

            print_team_debug(
                teams=result.teams,
                title=debug_title,
            )

        reporting = create_reporting_components(config)
        if self.artifact is None:
            exported_path = reporting.exporter.export(result=result, output=config.paths.output_report)
        else:
            exported_path = self.artifact.export(reporting.exporter, result)
        if self.console:
            print_result(result=result, scoring_model=reporting.scoring_model)
            if isinstance(result, GlobalReportResult):
                print_global_optimization(result)
            print_objective_breakdown(result)
            print_report_path(exported_path)
        return result
