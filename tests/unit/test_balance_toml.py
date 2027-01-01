from dataclasses import replace
from pathlib import Path

import pytest

from configuration.application_config import ApplicationConfig
from configuration.balance_toml import BalanceConfigError, effective_balance_config


def test_full_config_and_explicit_overrides(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    directory = tmp_path / "event"
    directory.mkdir()
    path = directory / "balance.toml"
    path.write_text(
        'schema_version=1\n[balance]\nsource="csv"\nmode="global"\ninput="in.csv"\n'
        'output="out.html"\nteams=4\nteam_size=3\ntitle="File title"\n'
        "[global]\nuse_incumbent=false\nmaximum_nodes=123\nmaximum_evaluations=456\n"
        "maximum_elapsed_seconds=5.5\n",
        encoding="utf-8",
    )
    config = effective_balance_config(path.relative_to(tmp_path), {})
    assert config.paths.generated_stats == directory / "in.csv"
    assert config.paths.output_report == directory / "out.html"
    assert config.global_search.use_incumbent is False
    assert config.global_search.maximum_nodes == 123
    assert config.global_search.maximum_evaluations == 456
    assert config.global_search.maximum_elapsed_seconds == 5.5
    overridden = effective_balance_config(
        path,
        {
            "input": str(tmp_path / "other.csv"),
            "output": "other.html",
            "mode": "fast",
            "teams": 2,
            "title": "CLI",
        },
    )
    assert overridden.paths.generated_stats == tmp_path / "other.csv"
    assert overridden.paths.output_report == tmp_path / "other.html"
    assert overridden.optimization_mode.value == "fast"
    assert (
        overridden.event.number_of_teams,
        overridden.event.team_size,
        overridden.event.report_title,
    ) == (2, 3, "CLI")
    assert overridden.global_search == config.global_search


def test_partial_file_completed_by_cli(tmp_path):
    defaults = ApplicationConfig.production_defaults()
    path = tmp_path / "partial.toml"
    path.write_text("schema_version=1\n[global]\nmaximum_elapsed_seconds=3")
    config = effective_balance_config(path, {"source": "csv", "input": "stats.csv"})
    assert config.event == defaults.event
    assert config.optimization_mode == defaults.optimization_mode
    assert config.global_search.maximum_nodes == defaults.global_search.maximum_nodes
    assert config.global_search.maximum_elapsed_seconds == 3
    assert config.paths.output_report == defaults.paths.output_report


def test_offline_defaults_without_optional_overrides():
    defaults = ApplicationConfig.production_defaults()
    config = effective_balance_config(None, {"source": "csv", "input": "stats.csv"})
    assert config == replace(
        defaults,
        paths=replace(defaults.paths, generated_stats=Path.cwd() / "stats.csv"),
        faceit=replace(defaults.faceit, run_import=False),
    )
    assert config.global_search.use_incumbent is True


@pytest.mark.parametrize("key,value", [
    ("maximum_nodes", 2**64), ("maximum_evaluations", 1), ("maximum_elapsed_seconds", 0.125),
])
def test_one_budget_override(tmp_path, key, value):
    path = tmp_path / "budgets.toml"
    path.write_text("schema_version=1\n[global]\nmaximum_nodes=123\nmaximum_evaluations=456\n"
                    "maximum_elapsed_seconds=7.5\nuse_incumbent=false")
    flags = {"source": "csv", "input": "stats.csv"}
    original = effective_balance_config(path, flags).global_search
    actual = effective_balance_config(path, {**flags, key: value})
    assert actual.global_search == replace(original, **{key: value})


@pytest.mark.parametrize(
    "snippet,key",
    [
        ("", "schema_version"),
        ("schema_version=true", "schema_version"),
        ("schema_version=2", "schema_version"),
        ("schema_version=1.0", "schema_version"),
        ('schema_version="1"', "schema_version"),
        ("schema_version=1\nextra=1", "extra"),
        ("schema_version=1\nbalance=1", "balance"),
        ("schema_version=1\nglobal=[]", "global"),
    ],
)
def test_invalid_root(tmp_path, snippet, key):
    path = tmp_path / "test.toml"
    path.write_text(snippet)
    with pytest.raises(BalanceConfigError, match=key):
        effective_balance_config(path, {})


@pytest.mark.parametrize(
    "key,value",
    [
        ("balance.source", '"unknown"'),
        ("balance.source", "1"),
        ("balance.mode", '"FAST"'),
        ("balance.mode", "[]"),
        ("balance.input", '""'),
        ("balance.input", "1"),
        ("balance.output", "false"),
        ("balance.output", '" "'),
        ("balance.title", "[]"),
        ("balance.title", '"  "'),
        ("balance.teams", "true"),
        ("balance.teams", "0"),
        ("balance.team_size", "2.0"),
        ("balance.team_size", '"5"'),
        ("global.use_incumbent", "1"),
        ("global.maximum_nodes", "1.5"),
        ("global.maximum_nodes", "false"),
        ("global.maximum_evaluations", "-1"),
        ("global.maximum_evaluations", '"10"'),
        ("global.maximum_elapsed_seconds", "true"),
        ("global.maximum_elapsed_seconds", "nan"),
        ("global.maximum_elapsed_seconds", "inf"),
        ("global.maximum_elapsed_seconds", "0"),
        ("global.require_proof", "true"),
        ("balance.extra.nested", "1"),
        ("global.maximum_nodes", "{ nested=1 }"),
    ],
)
def test_invalid_field_even_when_overridden(tmp_path, key, value):
    path = tmp_path / "test.toml"
    path.write_text(f"schema_version=1\n{key}={value}\n")
    with pytest.raises(BalanceConfigError) as exc:
        effective_balance_config(
            path, {"source": "csv", "input": "stats.csv", "mode": "fast"}
        )
    assert ".".join(key.split(".")[:2]) in str(exc.value)


def test_unreadable_config(monkeypatch, tmp_path):
    path = tmp_path / "private.toml"

    def denied(*args):
        raise PermissionError("access denied")

    monkeypatch.setattr(Path, "open", denied)
    with pytest.raises(BalanceConfigError, match="private.toml.*access denied"):
        effective_balance_config(path, {})


def test_faceit_paths_and_source_precedence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    event = tmp_path / "event"
    event.mkdir()
    path = event / "lan.toml"
    path.write_text('schema_version=1\n[balance]\nsource="faceit"\ninput="roster.csv"\n'
                    'stats_output="stats.csv"\noutput="report.html"')
    config = effective_balance_config(path, {})
    assert config.faceit.run_import
    assert config.paths.source_players == event / "roster.csv"
    assert config.paths.generated_stats == event / "stats.csv"
    overridden = effective_balance_config(path, {"stats_output": "new.csv"})
    assert overridden.paths == replace(config.paths, generated_stats=tmp_path / "new.csv")
    with pytest.raises(BalanceConfigError, match="stats-output"):
        effective_balance_config(path, {"source": "csv"})
    defaults = ApplicationConfig.production_defaults()
    assert effective_balance_config(None, {"source": "faceit", "input": "roster.csv"}
                                    ).paths.generated_stats == defaults.paths.generated_stats


@pytest.mark.parametrize("snippet", ['api_key="test"', 'stats_output=1', 'stats_output=""'])
def test_invalid_faceit_fields(tmp_path, snippet):
    path = tmp_path / "bad.toml"
    path.write_text(f'schema_version=1\n[balance]\nsource="faceit"\ninput="roster.csv"\n{snippet}')
    with pytest.raises(BalanceConfigError):
        effective_balance_config(path, {})


def test_yaml_does_not_change_effective_configuration(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = tmp_path / "event.toml"
    path.write_text('schema_version=1\n[balance]\nteams=3\nteam_size=6\n')
    flags = {"source": "csv", "input": "stats.csv"}
    defaults = ApplicationConfig.production_defaults()
    baseline = effective_balance_config(None, flags)
    expected = replace(
        baseline, event=replace(defaults.event, number_of_teams=2, team_size=6)
    )

    def resolve():
        return effective_balance_config(path, {**flags, "teams": 2})

    assert resolve() == expected
    Path("config.yaml").write_text("teams:\n  count: 8\n  size: 9\n")
    assert ApplicationConfig.production_defaults() == defaults
    assert effective_balance_config(None, flags) == baseline
    assert resolve() == expected
