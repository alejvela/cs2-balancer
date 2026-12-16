"""Command-line adapter for the installed cs2-balancer distribution."""

import argparse
import csv
import json
import sys
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path

from cli_contract import Diagnostic, ExitCode


class UsageError(Exception):
    pass


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def _balance(config, path, overwrite, console, published):
    from application.artifact_publisher import ArtifactPublisher
    from application.balance_workflow import BalanceWorkflow
    from application.faceit_balance import run_online_balance

    if config.faceit.run_import:
        return run_online_balance(
            config, path, overwrite, console=console, published=published
        )
    protected = {
        "input CSV": config.paths.generated_stats,
        "source roster": config.paths.source_players,
        "FACEIT diagnostics": config.paths.faceit_errors,
    }
    if path is not None:
        protected["configuration file"] = path
    with ArtifactPublisher(
        config.paths.output_report, protected, overwrite
    ).stage() as artifact:
        result = BalanceWorkflow(artifact, console=console).run(config)
        published["html"] = str(artifact.destination)
        return result


def _classify(error):
    from application.artifact_publisher import (
        ArtifactCollision,
        ArtifactPermissionError,
        ArtifactPublicationError,
    )
    from application.balance_validation import RosterValidationError
    from application.faceit_balance import FaceitAuthorizationError, FaceitServiceError
    from configuration.balance_toml import BalanceConfigError, ConfigFileAccessError
    from importers.balance_source import MissingFaceitCredential
    from importers.csstats_importer import CsvImportError
    from models.roster_error import RosterDataError
    from optimizer.global_search.global_optimizer import NoUsableResultError

    classifications = (
        (ConfigFileAccessError, Diagnostic.FILESYSTEM_FAILURE),
        (BalanceConfigError, Diagnostic.INVALID_CONFIGURATION),
        (MissingFaceitCredential, Diagnostic.MISSING_FACEIT_CREDENTIAL),
        (
            (
                RosterValidationError,
                RosterDataError,
                CsvImportError,
                UnicodeDecodeError,
                csv.Error,
            ),
            Diagnostic.INVALID_ROSTER,
        ),
        (FaceitAuthorizationError, Diagnostic.FACEIT_AUTH_FAILURE),
        (FaceitServiceError, Diagnostic.FACEIT_SERVICE_FAILURE),
        (ArtifactCollision, Diagnostic.ARTIFACT_COLLISION),
        (ArtifactPermissionError, Diagnostic.ARTIFACT_PERMISSION_DENIED),
        (ArtifactPublicationError, Diagnostic.ARTIFACT_PUBLICATION_FAILURE),
        (OSError, Diagnostic.FILESYSTEM_FAILURE),
        (NoUsableResultError, Diagnostic.NO_USABLE_RESULT),
    )
    for types, diagnostic in classifications:
        if isinstance(error, types):
            return diagnostic
    return Diagnostic.INTERNAL_ERROR


def _success(document, config, result):
    from application.results.global_report_result import GlobalReportResult

    summary = {"usable": True, "final_score": result.final_score}
    if not result.evaluation_only:
        summary["initial_score"] = result.initial_score
    if isinstance(result, GlobalReportResult):
        summary.update(
            optimality_proven=result.optimality_proven,
            stopped_by_limit=result.stopped_by_limit,
        )
    return dict(
        document,
        status="success",
        result=summary,
        mode="preassigned"
        if result.evaluation_only
        else config.optimization_mode.value,
        evaluation_only=result.evaluation_only,
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = Parser(exit_on_error=False, prog="cs2-balancer", allow_abbrev=False)
    parser.add_argument(
        "--version", action="store_true", help="show the installed version and exit"
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    balance = commands.add_parser(
        "balance",
        help="Balance a roster of players.",
        description="Balance a roster of players.",
        argument_default=argparse.SUPPRESS,
        exit_on_error=False,
        allow_abbrev=False,
    )
    balance.add_argument(
        "--json", action="store_true", help="write one operational JSON document"
    )
    verbosity = balance.add_mutually_exclusive_group()
    verbosity.add_argument("--quiet", action="store_true", help="suppress progress")
    verbosity.add_argument(
        "--verbose", action="store_true", help="include diagnostic progress"
    )
    balance.add_argument("--config", type=Path, help="explicit versioned TOML file")
    balance.add_argument(
        "--overwrite",
        action="store_true",
        default=False,
        help="replace existing output files",
    )
    balance.add_argument(
        "--source", choices=["csv", "faceit"], help="player data source"
    )
    balance.add_argument("--input", help="statistics CSV or initial FACEIT roster")
    balance.add_argument(
        "--stats-output", help="destination for generated FACEIT statistics"
    )
    balance.add_argument("--output", help="HTML report path")
    balance.add_argument(
        "--mode", choices=["fast", "stable", "global"], help="optimization mode"
    )
    balance.add_argument("--teams", type=int, help="number of teams")
    balance.add_argument("--team-size", type=int, help="players per team")
    balance.add_argument("--title", help="HTML report title")
    incumbent = balance.add_mutually_exclusive_group()
    incumbent.add_argument(
        "--global-use-incumbent",
        dest="use_incumbent",
        action="store_const",
        const=True,
        help="start GLOBAL with an incumbent solution",
    )
    incumbent.add_argument(
        "--global-no-incumbent",
        dest="use_incumbent",
        action="store_const",
        const=False,
        help="start GLOBAL without an incumbent solution",
    )
    balance.add_argument(
        "--global-max-nodes",
        dest="maximum_nodes",
        type=int,
        metavar="N",
        help="maximum nodes visited by GLOBAL",
    )
    balance.add_argument(
        "--global-max-evaluations",
        dest="maximum_evaluations",
        type=int,
        metavar="N",
        help="maximum complete solutions evaluated by GLOBAL",
    )
    balance.add_argument(
        "--global-max-seconds",
        dest="maximum_elapsed_seconds",
        type=float,
        metavar="SECONDS",
        help="elapsed time budget for GLOBAL",
    )
    tournament = commands.add_parser(
        "tournament-report",
        exit_on_error=False,
        help="Generate a tournament report.",
        description="Generate a tournament report.",
        allow_abbrev=False,
    )

    tournament.add_argument(
        "--input", type=Path, required=True, help="tournament root directory"
    )
    tournament.add_argument(
        "--output", type=Path, required=True, help="report path outside the tournament"
    )
    tournament.add_argument(
        "--tournament-id", required=True, help="explicit tournament identifier"
    )
    tournament.add_argument("--title", default="CS2 LAN \u00b7 Informe del torneo")
    tournament.add_argument(
        "--best-of", action="append", default=[], metavar="SERIES=N"
    )
    tournament.add_argument(
        "--allow-partial", action="store_true", help="accept a published partial report"
    )
    tournament.add_argument(
        "--overwrite", action="store_true", help="replace an existing report"
    )
    tournament.add_argument(
        "--json", action="store_true", help="write one operational JSON document"
    )
    verbosity = tournament.add_mutually_exclusive_group()
    verbosity.add_argument("--quiet", action="store_true", help="suppress progress")
    verbosity.add_argument(
        "--verbose", action="store_true", help="include diagnostic progress"
    )

    argv = list(sys.argv[1:] if argv is None else argv)
    command = next(
        (token for token in argv if token in {"balance", "tournament-report"}), None
    )
    json_output = command is not None and "--json" in argv
    document = dict(
        schema_version=1,
        command="balance",
        status="error",
        source=None,
        mode=None,
        evaluation_only=None,
        result=None,
        artifacts={},
    )
    if command == "tournament-report":
        document = dict(schema_version=1, command=command, status="error", artifacts={})
    detail = None
    try:
        args, unknown = parser.parse_known_args(argv)
        if unknown:
            # Unsupported arguments may contain credentials. Do not echo their values.
            parser.error("unrecognized arguments (see --help)")
        if args.version and args.command is None:
            try:
                version = metadata.version("cs2-balancer")
            except metadata.PackageNotFoundError:
                version = "unknown (distribution metadata unavailable)"
            print(f"{parser.prog} {version}")
            return 0
        if args.command is None:
            parser.error("a command is required")
        if args.command == "balance":
            from configuration.balance_toml import (
                effective_balance_config,
            )

            flags = vars(args).copy()
            del flags["version"], flags["command"]
            overwrite = flags.pop("overwrite")
            path = flags.pop("config", None)
            flags.pop("json", None)
            quiet = flags.pop("quiet", False)
            verbose = flags.pop("verbose", False)
            config = effective_balance_config(path, flags)
            document.update(
                source="faceit" if config.faceit.run_import else "csv",
                mode=config.optimization_mode.value,
            )
            if verbose or (json_output and not quiet):
                print(f"Balancing {document['source']} roster.", file=sys.stderr)
            if verbose:
                print(
                    f"Mode {document['mode']}, {config.event.number_of_teams} teams.",
                    file=sys.stderr,
                )
            result = _balance(
                config,
                path,
                overwrite,
                not (quiet or json_output),
                document["artifacts"],
            )
            if json_output:
                print(json.dumps(_success(document, config, result), allow_nan=False))
            return ExitCode.SUCCESS
        from application.tournament_operator import TournamentDiagnostic, run_report

        if args.verbose:
            print(
                "Importing tournament folders and validating series metadata.",
                file=sys.stderr,
            )
        try:
            run_report(args, document)
        except TournamentDiagnostic as error:
            diagnostic = error.diagnostic
        else:
            if document["status"] == "partial":
                print(
                    "Partial tournament report accepted. See HTML diagnostics.",
                    file=sys.stderr,
                )
            if args.json:
                print(json.dumps(document, allow_nan=False))
            elif not args.quiet:
                print(
                    f"Published {document['status']} report: {document['artifacts']['html']}"
                )
            return ExitCode.SUCCESS
    except KeyboardInterrupt:
        diagnostic = Diagnostic.INTERRUPTED
    except SystemExit as exit_status:
        return int(exit_status.code)
    except argparse.ArgumentError as error:
        diagnostic = Diagnostic.INVALID_ARGUMENT
        detail = f"invalid choice or incompatible value for {error.argument_name or 'command'}"
        if command == "tournament-report" and error.argument_name is None:
            detail = "Check required arguments --input, --output and --tournament-id."
    except UsageError as error:
        diagnostic = Diagnostic.INVALID_ARGUMENT
        detail = str(error)
    except Exception as error:
        diagnostic = _classify(error)
        if diagnostic is Diagnostic.INVALID_CONFIGURATION:
            from configuration.balance_toml import UnknownConfigKey

            detail = (
                "Unknown configuration key."
                if isinstance(error, UnknownConfigKey)
                else str(error)
            )

    error_data = diagnostic.error(detail)
    if diagnostic in (Diagnostic.INVALID_ARGUMENT, Diagnostic.INVALID_CONFIGURATION):
        parser.print_usage(sys.stderr)
    print(
        f"cs2-balancer {command or 'balance'}: error: {diagnostic.name}: {error_data['message']}",
        file=sys.stderr,
    )
    if json_output:
        print(json.dumps(dict(document, error=error_data), allow_nan=False))
    return error_data["code"]
