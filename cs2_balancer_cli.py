"""Command-line adapter for the installed cs2-balancer distribution."""

import argparse
import csv
import sys
from collections.abc import Sequence
from dataclasses import replace
from importlib import metadata
from pathlib import Path


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _balance(args: argparse.Namespace) -> int:
    from application.balance_validation import RosterValidationError
    from application.balance_workflow import BalanceWorkflow
    from configuration.application_config import ApplicationConfig
    from importers.csstats_importer import CsvImportError
    from optimizer.modes.optimization_mode import OptimizationMode

    defaults = ApplicationConfig.production_defaults()
    event = defaults.event
    config = replace(
        defaults,
        faceit=replace(defaults.faceit, run_import=False),
        paths=replace(
            defaults.paths,
            generated_stats=args.input,
            output_report=args.output
            if args.output is not None
            else defaults.paths.output_report,
        ),
        event=replace(
            event,
            number_of_teams=args.teams
            if args.teams is not None
            else event.number_of_teams,
            team_size=args.team_size if args.team_size is not None else event.team_size,
            report_title=args.title if args.title is not None else event.report_title,
        ),
        optimization_mode=OptimizationMode(args.mode)
        if args.mode is not None
        else defaults.optimization_mode,
    )
    try:
        # The legacy HTML exporter supplies this suffix for extensionless paths.
        report = config.paths.output_report
        if report.suffix.casefold() != ".html":
            report = report.with_suffix(".html")
        if report.exists() and args.input.exists() and report.samefile(args.input):
            raise ValueError("the HTML destination refers to the input CSV")
        BalanceWorkflow().run(config)
    except (
        OSError,
        ValueError,
        csv.Error,
        CsvImportError,
        RosterValidationError,
    ) as error:
        print(f"cs2-balancer balance: {error}", file=sys.stderr)
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cs2-balancer", allow_abbrev=False)
    parser.add_argument(
        "--version", action="store_true", help="show the installed version and exit"
    )
    commands = parser.add_subparsers(dest="command", metavar="COMMAND")
    balance = commands.add_parser(
        "balance",
        help="Balance a roster of players.",
        description="Balance a roster of players.",
        allow_abbrev=False,
    )
    balance.add_argument(
        "--source", choices=["csv"], required=True, help="local roster source"
    )
    balance.add_argument(
        "--input", type=Path, required=True, help="player statistics CSV"
    )
    balance.add_argument("--output", type=Path, help="HTML report path")
    balance.add_argument(
        "--mode", choices=["fast", "stable", "global"], help="optimization mode"
    )
    balance.add_argument("--teams", type=_positive_int, help="number of teams")
    balance.add_argument("--team-size", type=_positive_int, help="players per team")
    balance.add_argument("--title", help="HTML report title")
    commands.add_parser(
        "tournament-report",
        help="Generate a tournament report.",
        description="Generate a tournament report.",
        allow_abbrev=False,
    )

    try:
        args = parser.parse_args(argv)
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
            return _balance(args)
        parser.error(f"{args.command} is not available yet")
    except KeyboardInterrupt:
        return 130
    except SystemExit as exit_status:
        # argparse uses SystemExit for both help and usage errors.
        return int(exit_status.code)
