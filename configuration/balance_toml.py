"""Version 1 operator configuration for balance runs."""

import math
import tomllib
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from configuration.application_config import ApplicationConfig
from optimizer.modes.optimization_mode import OptimizationMode

BALANCE_KEYS = {"source", "mode", "input", "output", "stats_output", "teams", "team_size", "title"}
GLOBAL_KEYS = {
    "use_incumbent",
    "maximum_nodes",
    "maximum_evaluations",
    "maximum_elapsed_seconds",
}


class BalanceConfigError(ValueError):
    """An explicit configuration source could not be read or validated."""


class ConfigFileAccessError(BalanceConfigError):
    """The explicitly requested file could not be opened."""


class UnknownConfigKey(BalanceConfigError):
    """The offending key is user input and unsuitable for CLI diagnostics."""


def _check_keys(values: dict, allowed: set[str], section: str) -> None:
    for key in sorted(values.keys() - allowed):
        raise UnknownConfigKey(f"unknown configuration key: {section}{key}")


def _validate(section: str, values: dict, allowed: set[str]) -> None:
    if not isinstance(values, dict):
        raise BalanceConfigError(f"{section} must be a table")
    _check_keys(values, allowed, f"{section}.")
    for key, value in values.items():
        if key == "source":
            valid = value in ("csv", "faceit")
        elif key == "mode":
            valid = value in ("fast", "stable", "global")
        elif key in ("teams", "team_size", "maximum_nodes", "maximum_evaluations"):
            valid = type(value) is int and value > 0
        elif key == "use_incumbent":
            valid = type(value) is bool
        elif key == "maximum_elapsed_seconds":
            try:
                valid = (
                    type(value) in (int, float) and value > 0 and math.isfinite(value)
                )
            except OverflowError:
                valid = False
        else:
            valid = isinstance(value, str) and bool(value.strip())
            if valid and key in ("input", "output", "stats_output"):
                valid = "\x00" not in value
        if not valid:
            raise BalanceConfigError(f"invalid value for {section}.{key} (--{key.replace('_', '-')})")


def _read(path: Path) -> tuple[dict, dict]:
    try:
        with path.open("rb") as stream:
            document = tomllib.load(stream)
    except OSError as error:
        raise ConfigFileAccessError(f"--config {path}: {error}") from error
    except ValueError as error:
        raise BalanceConfigError("Invalid TOML configuration") from error
    version = document.get("schema_version")
    if type(version) is not int or version != 1:
        raise BalanceConfigError("schema_version must be the integer 1")
    _check_keys(document, {"schema_version", "balance", "global"}, "")
    balance = document.get("balance", {})
    limits = document.get("global", {})
    _validate("balance", balance, BALANCE_KEYS)
    _validate("global", limits, GLOBAL_KEYS)
    for key in ("input", "output", "stats_output"):
        if key in balance:
            balance[key] = path.absolute().parent / balance[key]
    return balance, limits


def effective_balance_config(
    path: Path | None, overrides: Mapping
) -> ApplicationConfig:
    balance, limits = _read(path) if path is not None else ({}, {})
    flags = dict(overrides)
    global_flags = {key: flags.pop(key) for key in GLOBAL_KEYS if key in flags}
    _validate("global", global_flags, GLOBAL_KEYS)
    limits.update(global_flags)
    _validate("balance", flags, BALANCE_KEYS)
    for key in ("input", "output", "stats_output"):
        if key in flags:
            flags[key] = Path.cwd() / flags[key]
    balance.update(flags)
    for key in ("source", "input"):
        if key not in balance:
            raise BalanceConfigError(f"balance.{key} is required (TOML or --{key})")

    defaults = ApplicationConfig.production_defaults()
    online = balance["source"] == "faceit"
    if not online and "stats_output" in balance:
        raise BalanceConfigError("--stats-output requires source faceit")
    event = defaults.event
    return replace(
        defaults,
        faceit=replace(defaults.faceit, run_import=online),
        paths=replace(
            defaults.paths,
            source_players=balance["input"] if online else defaults.paths.source_players,
            generated_stats=(balance.get("stats_output", defaults.paths.generated_stats)
                             if online else balance["input"]),
            output_report=balance.get("output", defaults.paths.output_report),
        ),
        event=replace(
            event,
            number_of_teams=balance.get("teams", event.number_of_teams),
            team_size=balance.get("team_size", event.team_size),
            report_title=balance.get("title", event.report_title),
        ),
        optimization_mode=OptimizationMode(
            balance.get("mode", defaults.optimization_mode)
        ),
        global_search=replace(defaults.global_search, **limits),
    )
