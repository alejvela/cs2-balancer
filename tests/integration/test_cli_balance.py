import os
from dataclasses import replace
from pathlib import Path

import pytest

import cs2_balancer_cli as cli
from application.balancing_application import BalancingApplication
from configuration.application_config import ApplicationConfig
from importers import balance_source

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
def test_offline_results(monkeypatch, mode, assigned, incumbent):
    source = write_roster((1, 1, 2, 2)) if assigned else write_roster()
    original = source.read_bytes()
    defaults = ApplicationConfig.production_defaults()
    if not incumbent:
        defaults = replace(
            defaults, global_search=replace(defaults.global_search, use_incumbent=False)
        )
    monkeypatch.setattr(
        ApplicationConfig, "production_defaults", classmethod(lambda cls: defaults)
    )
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
    assert cli.main(args) == 0
    (result,) = results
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
    assert cli.main(ARGS) == 1
    assert "cs2-balancer balance:" in capsys.readouterr().err
    assert not Path("output/lan_report.html").exists()


def test_interrupt_and_unexpected_failure(monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr("application.balance_workflow.BalanceWorkflow.run", interrupt)
    assert cli.main(ARGS) == 130

    def fail(*args):
        raise RuntimeError("internal failure")

    monkeypatch.setattr("application.balance_workflow.BalanceWorkflow.run", fail)
    with pytest.raises(RuntimeError, match="internal failure"):
        cli.main(ARGS)


def test_html_destination_link_cannot_modify_csv(capsys):
    source = write_roster()
    original = source.read_bytes()
    os.link(source, "report.html")
    assert cli.main([*ARGS, "--output", "report"]) == 1
    assert "input CSV" in capsys.readouterr().err
    assert source.read_bytes() == original
