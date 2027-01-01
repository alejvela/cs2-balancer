import json
import os
from dataclasses import replace
from pathlib import Path

import pytest

import cs2_balancer_cli as cli
import main
from application.balancing_application import BalancingApplication
from configuration.application_config import ApplicationConfig
from importers import balance_source
from optimizer.modes.optimization_mode import OptimizationMode
from tests.acceptance.test_v08_engine_contracts import acceptance_config

ARGS = [
    "balance",
    "--source",
    "csv",
    "--input",
    "stats.csv",
    "--teams",
    "2",
    "--team-size",
    "2",
]


def write_roster(teams=("", "", "", ""), ids=("A", "B", "C", "D")):
    path = Path("stats.csv")
    path.write_text(
        "Nick,SteamID,ELO,KD,Team\n"
        + "\n".join(
            f"Player{i},{identity},{1400 + 100 * i},1.0,{team}"
            for i, (identity, team) in enumerate(zip(ids, teams, strict=True))
        ),
        encoding="utf-8",
    )
    return path


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def forbidden(*args, **kwargs):
        pytest.fail("offline balance attempted network or credential access")

    for name in (
        "run_faceit_import",
        "get_faceit_api_key",
        "FaceitApiClient",
        "FaceitScraper",
    ):
        monkeypatch.setattr(balance_source, name, forbidden)
    monkeypatch.setattr("socket.socket.connect", forbidden)
    monkeypatch.setattr("requests.sessions.Session.__init__", forbidden)


@pytest.mark.parametrize("legacy", [True, False], ids=["main", "cli"])
@pytest.mark.parametrize(
    "incumbent,nodes,proven",
    [(True, 1000, True), (False, 1000, True), (True, 1, False),
     (False, 5, False), (False, 1, None)],
)
def test_global_console_matches_certificate(legacy, incumbent, nodes, proven, monkeypatch, capsys):
    source = write_roster()
    output = Path("report.html")
    results = []
    run = BalancingApplication.run

    def observe(application, request):
        result = run(application, request)
        results.append(result)
        return result

    monkeypatch.setattr(BalancingApplication, "run", observe)
    if legacy:
        config = acceptance_config(
            OptimizationMode.GLOBAL, use_incumbent=incumbent, maximum_nodes=nodes
        )
        config = replace(
            config, debug_final_teams=True,
            paths=replace(config.paths, generated_stats=source, output_report=output),
        )
        monkeypatch.setattr(ApplicationConfig, "production_defaults", classmethod(lambda cls: config))
        code = main.main()
    else:
        flag = "--global-use-incumbent" if incumbent else "--global-no-incumbent"
        code = cli.main([*ARGS, "--mode", "global", "--output", str(output),
                         "--global-max-nodes", str(nodes), flag])

    lines = capsys.readouterr().out.splitlines()
    headings = [line for line in lines if line.startswith("EQUIPOS ")]
    if proven is None:
        assert code == (1 if legacy else 8)
        assert not results and not headings
        assert not list(Path.cwd().rglob("*.html"))
        return

    assert code == 0
    (result,) = results
    assert result.optimality_proven is result.proof_certificate.optimality_proven is proven
    assert result.stopped_by_limit is (not proven)
    assert (result.initial_score is None) is (not incumbent)
    assert headings == ["EQUIPOS ÓPTIMOS GLOBAL" if proven else "EQUIPOS GLOBAL"]
    assert f"Óptimo demostrado:      {'SÍ' if proven else 'NO'}" in lines
    assert output.is_file()


@pytest.mark.parametrize(
    "mode,assigned,incumbent",
    [
        ("fast", False, True),
        ("stable", False, True),
        (None, False, True),
        ("global", False, False),
        ("global", True, True),
    ],
)
def test_offline_results(monkeypatch, mode, assigned, incumbent, capsys):
    source = write_roster((1, 1, 2, 2)) if assigned else write_roster()
    original = source.read_bytes()
    run = BalancingApplication.run
    results = []

    def observe(application, request):
        result = run(application, request)
        results.append(result)
        return result

    monkeypatch.setattr(BalancingApplication, "run", observe)
    args = ARGS + ["--output", "reports/custom.html", "--title", "Offline LAN"]
    if mode:
        args += ["--mode", mode]
    if not incumbent:
        args.append("--global-no-incumbent")
    assert cli.main([*args, "--json"]) == 0
    (result,) = results
    projection = json.loads(capsys.readouterr().out)["result"]
    assert projection["final_score"] == result.final_score
    if not assigned:
        assert projection["initial_score"] == result.initial_score
    if not assigned and mode in (None, "global"):
        assert projection["optimality_proven"] is result.proof_certificate.optimality_proven
        assert projection["stopped_by_limit"] is result.stopped_by_limit
    assert result.evaluation_only is assigned
    assert result.metadata["source"] == "CSV"
    assert result.metadata["mode"] == result.mode.value
    assert result.metadata["optimization_mode"] == (
        None if assigned else mode or "global"
    )
    assert [len(team.players) for team in result.teams] == [2, 2]
    if assigned:
        assert all(
            player.team_number == team.id
            for team in result.teams
            for player in team.players
        )
    elif mode in (None, "global"):
        assert result.search_exhausted and result.proof_certificate.optimality_proven
        assert result.optimality_proven
        assert (result.initial_score is None) is (not incumbent)
    html = Path("reports/custom.html").read_text(encoding="utf-8")
    assert all(f"Player{i}" in html for i in range(4))
    assert "Offline LAN" in html
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "case", ["missing", "incomplete", "duplicates", "partial", "invalid-team"]
)
def test_invalid_roster(case, capsys):
    if case == "incomplete":
        write_roster(("", ""), ("A", "B"))
    elif case == "duplicates":
        write_roster(ids=("A", "A", "C", "D"))
    elif case == "partial":
        write_roster((1, "", 2, 2))
    elif case == "invalid-team":
        write_roster((1, 1, 2, 3))
    assert cli.main(ARGS) == (7 if case == "missing" else 3)
    assert "cs2-balancer balance:" in capsys.readouterr().err
    assert not Path("output/lan_report.html").exists()


def test_interrupt_and_unexpected_failure(monkeypatch, capsys):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr("application.balance_workflow.BalanceWorkflow.run", interrupt)
    assert cli.main(ARGS) == 130

    def fail(*args):
        raise RuntimeError("internal failure")

    monkeypatch.setattr("application.balance_workflow.BalanceWorkflow.run", fail)
    assert cli.main([*ARGS, "--json"]) == 1
    out, err = capsys.readouterr()
    assert json.loads(out)["error"]["identifier"] == "INTERNAL_ERROR"
    assert "internal failure" not in err


def test_html_destination_link_cannot_modify_csv(capsys):
    source = write_roster()
    original = source.read_bytes()
    os.link(source, "report.html")
    assert cli.main([*ARGS, "--output", "report"]) == 7
    assert "ARTIFACT_COLLISION" in capsys.readouterr().err
    assert source.read_bytes() == original


@pytest.mark.parametrize(
    "mode,assigned,nodes,incumbent",
    [
        ("fast", False, 1000, True),
        ("stable", False, 1000, True),
        ("global", False, 1000, False),
        ("global", False, 1, True),
        ("global", True, 1, False),
    ],
)
def test_toml_balance_from_other_directory(
    mode, assigned, nodes, incumbent, monkeypatch, capsys
):
    event = Path("event")
    event.mkdir()
    source = write_roster((1, 1, 2, 2)) if assigned else write_roster()
    source.rename(event / source)
    path = event / "lan.toml"
    path.write_text(
        'schema_version=1\n[balance]\nsource="csv"\ninput="stats.csv"\n'
        'output="report.html"\nteams=2\nteam_size=2\nmode="global"\ntitle="Local LAN"\n'
        f"[global]\nmaximum_nodes=1000\nuse_incumbent={str(not incumbent).lower()}"
    )
    results = []
    run = BalancingApplication.run

    def observe(application, request):
        result = run(application, request)
        results.append(result)
        return result

    monkeypatch.setattr(BalancingApplication, "run", observe)
    flag = "--global-use-incumbent" if incumbent else "--global-no-incumbent"
    assert cli.main(["balance", "--config", str(path), "--mode", mode,
                     "--global-max-nodes", str(nodes), flag]) == 0
    (result,) = results
    assert result.evaluation_only is assigned
    assert result.metadata["optimization_mode"] == (None if assigned else mode)
    if mode == "global" and not assigned:
        assert (result.initial_score is None) is (not incumbent)
        assert result.stopped_by_limit is (nodes == 1)
        assert result.optimality_proven is (nodes != 1)
        assert result.proof_certificate.optimality_proven is (nodes != 1)
        headings = capsys.readouterr().out.splitlines()
        assert ("EQUIPOS ÓPTIMOS GLOBAL" in headings) is (nodes != 1)
        assert ("EQUIPOS GLOBAL" in headings) is (nodes == 1)
    html = (event / "report.html").read_text(encoding="utf-8")
    assert all(text in html for text in ("Local LAN", "Player0", "Player3"))


@pytest.mark.parametrize(
    "content",
    [
        None,
        "schema_version=None",
        "schema_version=1",
        "schema_version=1\n[global]\nmaximum_nodes=false",
    ],
)
def test_configuration_errors_before_workflow(content, monkeypatch, capsys):
    path = Path("bad.toml")
    if content is not None:
        path.write_text(content)
    monkeypatch.setattr(
        "application.balance_workflow.BalanceWorkflow.run",
        lambda *args: pytest.fail("invalid config reached workflow"),
    )
    assert cli.main(["balance", "--config", str(path)]) == (7 if content is None else 2)
    assert "error:" in capsys.readouterr().err
    assert not list(Path.cwd().rglob("*.html"))


def test_no_configuration_discovery(monkeypatch):
    from configuration import balance_toml

    for name in ("config.yaml", ".env", "balance.toml"):
        Path(name).write_text("deliberately invalid")
    monkeypatch.setattr(
        balance_toml, "_read", lambda *args: pytest.fail("implicit config read")
    )
    write_roster()
    assert cli.main([*ARGS, "--mode", "fast"]) == 0

@pytest.mark.parametrize("protected", ["stats.csv", "data/players.csv", "data/faceit_errors.csv", "event.toml"])
def test_explicit_overwrite_protects_operator_files(protected, monkeypatch, capsys):
    write_roster()
    Path("data").mkdir()
    config = Path("event.toml")
    config.write_text('schema_version=1')
    path = Path(protected)
    path.touch()
    original = path.read_bytes()
    monkeypatch.setattr(BalancingApplication, "run", lambda *args: pytest.fail("unexpected optimization"))
    assert cli.main([*ARGS, "--config", str(config), "--output", protected, "--overwrite"]) == 7
    assert "ARTIFACT_COLLISION" in capsys.readouterr().err
    assert path.read_bytes() == original

@pytest.mark.parametrize(
    "mode,extra,assigned,stopped",
    [
        ("fast", [], False, None),
        ("stable", [], False, None),
        ("global", [], False, False),
        ("global", ["--global-max-nodes", "1"], False, True),
        ("global", ["--global-no-incumbent"], False, False),
        ("global", [], True, None),
    ],
)
def test_operational_projection(mode, extra, assigned, stopped, capsys):
    write_roster((1, 1, 2, 2)) if assigned else write_roster()
    assert cli.main([*ARGS, "--mode", mode, "--json", *extra]) == 0
    out, err = capsys.readouterr()
    document = json.loads(out)
    assert err and "Player0" not in err + out
    assert document["schema_version"] == 1
    assert document["command"] == "balance" and document["status"] == "success"
    assert document["source"] == "csv"
    assert document["mode"] == ("preassigned" if assigned else mode)
    assert document["evaluation_only"] is assigned
    assert Path(document["artifacts"]["html"]).is_file()
    summary = document["result"]
    fields = {"usable", "final_score"}
    if not assigned:
        fields.add("initial_score")
        assert (summary["initial_score"] is None) is ("--global-no-incumbent" in extra)
    if stopped is not None:
        fields.update({"optimality_proven", "stopped_by_limit"})
        assert summary["stopped_by_limit"] is stopped
        assert summary["optimality_proven"] is (not stopped)
    assert set(summary) == fields and summary["usable"] is True


@pytest.mark.parametrize("verbosity", ["--quiet", "--verbose"])
@pytest.mark.parametrize("structured", [False, True])
def test_output_channels(verbosity, structured, capsys):
    write_roster()
    args = [*ARGS, verbosity]
    if structured:
        args.append("--json")
    assert cli.main(args) == 0
    out, err = capsys.readouterr()
    if structured:
        assert json.loads(out)["result"]["usable"]
    else:
        assert bool(out) is (verbosity == "--verbose")
    assert bool(err) is (verbosity == "--verbose")


@pytest.mark.parametrize("args,code,identifier", [
    (["--quiet", "--verbose"], 2, "INVALID_ARGUMENT"),
    (["--unknown", "sensitive-value"], 2, "INVALID_ARGUMENT"),
    (["--mode", "sensitive-value"], 2, "INVALID_ARGUMENT"),
    (["--global-max-nodes", "1", "--global-no-incumbent"], 8, "NO_USABLE_RESULT"),
])
def test_operational_errors(args, code, identifier, capsys):
    write_roster()
    assert cli.main([*ARGS, "--json", *args]) == code
    out, err = capsys.readouterr()
    document = json.loads(out)
    assert document["error"]["identifier"] == identifier
    assert document["error"]["code"] == code
    assert document["status"] == "error" and document["result"] is None
    assert document["evaluation_only"] is None
    if identifier == "INVALID_ARGUMENT":
        assert document["source"] is None and document["mode"] is None
    else:
        assert (document["source"], document["mode"]) == ("csv", "global")
    assert identifier in err and "sensitive-value" not in out + err


@pytest.mark.parametrize("failure,expected", [(KeyboardInterrupt, 130), (ValueError, 1)])
def test_safe_unexpected_error(failure, expected, monkeypatch, capsys):
    def fail(*args):
        raise failure("secret-token")
    monkeypatch.setattr(cli, "_balance", fail)
    assert cli.main([*ARGS, "--json", "--quiet"]) == expected
    out, err = capsys.readouterr()
    assert json.loads(out)["error"]["code"] == expected
    assert err and "secret-token" not in out + err


def test_nonfinite_json_becomes_internal_error(monkeypatch, capsys):
    from types import SimpleNamespace
    monkeypatch.setattr(cli, "_balance", lambda *args: SimpleNamespace(
        evaluation_only=False, final_score=float("nan"), initial_score=None))
    assert cli.main([*ARGS, "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["error"]["identifier"] == "INTERNAL_ERROR"

def test_malformed_csv_is_invalid_input(capsys):
    Path("stats.csv").write_text('Nick,SteamID,ELO,KD\n"unclosed,A,1500,1.0\n')
    assert cli.main([*ARGS, "--json", "--quiet"]) == 3
    out, err = capsys.readouterr()
    assert json.loads(out)["error"]["identifier"] == "INVALID_ROSTER"
    assert "INVALID_ROSTER" in err


def test_invalid_toml_key_does_not_leak(capsys):
    Path("config.toml").write_text('schema_version=1\n"secret-token"=42')
    assert cli.main([*ARGS, "--config", "config.toml", "--json"]) == 2
    out, err = capsys.readouterr()
    assert json.loads(out)["error"]["identifier"] == "INVALID_CONFIGURATION"
    assert "secret-token" not in err + out
