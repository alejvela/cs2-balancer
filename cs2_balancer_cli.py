"""Command-line adapter for the installed cs2-balancer distribution."""

import argparse
import csv
import sys
from collections.abc import Sequence
from importlib import metadata
from pathlib import Path


def _balance(config, path, overwrite) -> int:
    from application.artifact_publisher import ArtifactError, ArtifactPublisher
    from application.balance_validation import RosterValidationError
    from application.balance_workflow import BalanceWorkflow
    from application.faceit_balance import FaceitImportError, run_online_balance
    from importers.balance_source import MissingFaceitCredential
    from importers.csstats_importer import CsvImportError

    try:
        if config.faceit.run_import:
            run_online_balance(config, path, overwrite)
            return 0
        protected = {
            "input CSV": config.paths.generated_stats,
            "source roster": config.paths.source_players,
            "FACEIT diagnostics": config.paths.faceit_errors,
        }
        if path is not None:
            protected["configuration file"] = path
        with ArtifactPublisher(config.paths.output_report, protected, overwrite).stage() as artifact:
            BalanceWorkflow(artifact).run(config)
    except (
        FaceitImportError,
        MissingFaceitCredential,
        ArtifactError,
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
    balance.add_argument("--overwrite", action="store_true", default=False, help="replace existing output files")
    balance.add_argument("--source", choices=["csv", "faceit"], help="player data source")
    balance.add_argument("--input", help="statistics CSV or initial FACEIT roster")
    balance.add_argument("--stats-output", help="destination for generated FACEIT statistics")
    balance.add_argument("--output", help="HTML report path")
    balance.add_argument(
        "--mode", choices=["fast", "stable", "global"], help="optimization mode"
    )
    balance.add_argument("--teams", type=int, help="number of teams")
    balance.add_argument("--team-size", type=int, help="players per team")
    balance.add_argument("--title", help="HTML report title")
    incumbent = balance.add_mutually_exclusive_group()
    incumbent.add_argument(
        "--global-use-incumbent", dest="use_incumbent", action="store_const",
        const=True, help="start GLOBAL with an incumbent solution",
    )
    incumbent.add_argument(
        "--global-no-incumbent", dest="use_incumbent", action="store_const",
        const=False, help="start GLOBAL without an incumbent solution",
    )
    balance.add_argument("--global-max-nodes", dest="maximum_nodes", type=int,
                         metavar="N", help="maximum nodes visited by GLOBAL")
    balance.add_argument("--global-max-evaluations", dest="maximum_evaluations", type=int,
                         metavar="N", help="maximum complete solutions evaluated by GLOBAL")
    balance.add_argument("--global-max-seconds", dest="maximum_elapsed_seconds", type=float,
                         metavar="SECONDS", help="elapsed time budget for GLOBAL")
    commands.add_parser(
        "tournament-report",
        help="Generate a tournament report.",
        description="Generate a tournament report.",
        allow_abbrev=False,
    )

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
                BalanceConfigError,
                effective_balance_config,
            )

            flags = vars(args).copy()
            del flags["version"], flags["command"]
            overwrite = flags.pop("overwrite")
            path = flags.pop("config", None)
            try:
                config = effective_balance_config(path, flags)
            except BalanceConfigError as error:
                balance.error(str(error))
            return _balance(config, path, overwrite)
        parser.error(f"{args.command} is not available yet")
    except KeyboardInterrupt:
        return 130
    except SystemExit as exit_status:
        # argparse uses SystemExit for both help and usage errors.
        return int(exit_status.code)
