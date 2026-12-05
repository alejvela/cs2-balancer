"""Command-line adapter for the installed cs2-balancer distribution."""

import argparse
import csv
import sys
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("expected a positive integer")
    return number


def _balance(config) -> int:
    from application.balance_validation import RosterValidationError
    from application.balance_workflow import BalanceWorkflow
    from importers.csstats_importer import CsvImportError

    try:
        # The legacy HTML exporter supplies this suffix for extensionless paths.
        report = config.paths.output_report
        if report.suffix.casefold() != ".html":
            report = report.with_suffix(".html")
        if (
            report.exists()
            and config.paths.generated_stats.exists()
            and report.samefile(config.paths.generated_stats)
        ):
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
        argument_default=argparse.SUPPRESS,
        allow_abbrev=False,
    )
    balance.add_argument("--config", type=Path, help="explicit versioned TOML file")
    balance.add_argument("--source", choices=["csv"], help="local roster source")
    balance.add_argument("--input", help="player statistics CSV")
    balance.add_argument("--output", help="HTML report path")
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
            from configuration.balance_toml import (
                BalanceConfigError,
                effective_balance_config,
            )

            flags = vars(args).copy()
            del flags["version"], flags["command"]
            path = flags.pop("config", None)
            try:
                config = effective_balance_config(path, flags)
            except BalanceConfigError as error:
                balance.error(str(error))
            return _balance(config)
        parser.error(f"{args.command} is not available yet")
    except KeyboardInterrupt:
        return 130
    except SystemExit as exit_status:
        # argparse uses SystemExit for both help and usage errors.
        return int(exit_status.code)
