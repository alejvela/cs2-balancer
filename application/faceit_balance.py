"""Explicit online import and per-file publication for the operator CLI."""

import csv
from contextlib import ExitStack

from application.artifact_publisher import ArtifactError, ArtifactPublisher
from application.balance_validation import RosterValidationError, validate_players
from application.balance_workflow import BalanceWorkflow
from exporters.html_path import html_path
from importers import balance_source
from importers.csstats_importer import CssStatsImporter, CsvImportError
from models.roster_error import RosterDataError
from scrapers.csv_escraper_exporter import CsvScraperExporter
from scrapers.faceit.faceit_api_client import (
    FaceitApiError,
    FaceitGameNotFoundError,
    FaceitPlayerNotFoundError,
)


class FaceitImportError(RuntimeError):
    """An operator-safe online import diagnostic."""


class FaceitAuthorizationError(FaceitImportError):
    pass


class FaceitServiceError(FaceitImportError):
    pass


def _row_error(error):
    if isinstance(error, (FaceitPlayerNotFoundError, FaceitGameNotFoundError)):
        return "FACEIT player or game not found"
    if isinstance(error, FaceitApiError):
        if error.status_code in (401, 403):
            raise FaceitAuthorizationError(
                "FACEIT authentication or authorization failed"
            ) from None
        raise FaceitServiceError("FACEIT network or service failure") from None
    if isinstance(error, RosterDataError):
        return "Invalid FACEIT player or roster data"
    raise error


def run_online_balance(config, config_file, overwrite, *, console=True, published=None):
    if published is None:
        published = {}
    paths = config.paths
    inputs = {"source roster": paths.source_players}
    if config_file is not None:
        inputs["configuration file"] = config_file
    report = html_path(paths.output_report)
    stats = paths.generated_stats
    errors = paths.faceit_errors
    html_policy = ArtifactPublisher(
        paths.output_report,
        {
            **inputs,
            "generated statistics": stats,
            "FACEIT diagnostics": errors,
        },
        overwrite,
    )
    csv_inputs = {
        **inputs,
        "HTML report": report,
        "requested report": paths.output_report,
    }
    stats_policy = ArtifactPublisher(
        stats, {**csv_inputs, "FACEIT diagnostics": errors}, overwrite
    )
    errors_policy = ArtifactPublisher(
        errors, {**csv_inputs, "generated statistics": stats}, overwrite
    )

    with ExitStack() as stack:
        html = stack.enter_context(html_policy.stage())
        statistics = stack.enter_context(stats_policy.stage(csv=True))
        diagnostics = stack.enter_context(errors_policy.stage(csv=True))
        players = _import_players(config, statistics, diagnostics, published)
        result = BalanceWorkflow(html, console=console).run_players(config, stats, players)
        published["html"] = str(html.destination)
        return result


def _import_players(config, statistics, diagnostics, published):
    key = balance_source.get_faceit_api_key()
    try:
        records, _ = balance_source.scrape_faceit_records(
            config,
            key,
            expected_count=config.event.expected_player_count,
            row_error=_row_error,
        )
        failed = [record for record in records if not record.is_valid]
        if failed:
            CsvScraperExporter(include_errors=True).export(
                failed, diagnostics.temporary
            )
            published["diagnostics"] = str(diagnostics.publish())
            raise RosterValidationError(
                f"Invalid FACEIT roster: {len(failed)} failed player(s). See {diagnostics.destination}"
            )
        CsvScraperExporter(include_errors=False).export(records, statistics.temporary)
        players = CssStatsImporter(strict=config.event.importer_strict, operator_input=True).load(
            statistics.temporary
        )
        validate_players(players, config.event.expected_player_count)
        published["statistics"] = str(statistics.publish())
        return players
    except (RosterDataError, UnicodeDecodeError, csv.Error, CsvImportError) as error:
        raise RosterValidationError(
            "Invalid FACEIT roster or player statistics"
        ) from error
    except (ArtifactError, OSError, RosterValidationError, FaceitImportError):
        raise
    except Exception as error:
        # Foreign exceptions can contain raw request details. Keep those out of CLI output.
        raise FaceitImportError("Unexpected internal FACEIT import error") from error
