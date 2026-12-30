import csv
import json
import os
from pathlib import Path

import pytest
import requests

from application.balancing_application import BalancingApplication
from cs2_balancer_cli import main
from importers.csstats_importer import CssStatsImporter
from tests.integration.faceit_http_double import faceit_request

ARGS = [
    "balance",
    "--source",
    "faceit",
    "--input",
    "roster.csv",
    "--teams",
    "2",
    "--team-size",
    "1",
    "--stats-output",
    "stats.csv",
    "--output",
    "report.html",
]


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("FACEIT_API_KEY", "test-only-token")
    monkeypatch.setattr("time.sleep", lambda _: None)
    monkeypatch.setattr(requests.Session, "request", faceit_request)
    Path("roster.csv").write_text("Nick,Seed,Team\nA,1,\nB,1,\n")


@pytest.mark.parametrize(
    "mode,assigned",
    [("fast", False), ("stable", False), ("global", False), ("global", True)],
)
def test_online_result(mode, assigned, monkeypatch, capsys):
    if assigned:
        Path("roster.csv").write_text("Nick,Seed,Team\nA,1,2\nB,1,1\n")
    results = []
    run = BalancingApplication.run

    def observe(app, request):
        result = run(app, request)
        results.append(result)
        return result

    monkeypatch.setattr(BalancingApplication, "run", observe)
    assert main([*ARGS, "--mode", mode, "--json", "--quiet"]) == 0
    out, err = capsys.readouterr()
    document = json.loads(out)
    assert document["source"] == "faceit" and document["result"]["usable"]
    assert set(document["artifacts"]) == {"statistics", "html"}
    assert not err and "test-only-token" not in out
    (result,) = results
    assert result.evaluation_only is assigned
    assert result.metadata["source"] == "FACEIT"
    assert Path(result.metadata["source_file"]) == Path("stats.csv").resolve()
    with Path("stats.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [r["Seed"] for r in rows] == ["1", "1"]
    assert [r["Team"] for r in rows] == (["2", "1"] if assigned else ["", ""])
    assert Path("report.html").read_text(encoding="utf-8").rstrip().endswith("</html>")


def test_lookup_priority_and_statistics_provenance(monkeypatch):
    Path("roster.csv").write_text(
        "Nick,FaceitNickname,SteamID\nA,OnlineA,101\nB,,102\nC,,\n"
    )
    lookups = []

    def observe(session, method, url, params=None, timeout=None):
        if url.endswith("/players"):
            key = "game_player_id" if "game_player_id" in params else "nickname"
            lookups.append((key, params[key]))
            params = {"nickname": params[key]}
        return faceit_request(session, method, url, params, timeout)

    monkeypatch.setattr(requests.Session, "request", observe)
    assert main([*ARGS, "--teams", "3", "--mode", "fast", "--quiet"]) == 0
    assert lookups == [("nickname", "OnlineA"), ("game_player_id", "102"), ("nickname", "C")]
    with Path("stats.csv").open(encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    assert [row["Nick"] for row in rows] == ["A", "B", "C"]
    assert all(row["Source"].startswith("FACEIT") for row in rows)
    players = CssStatsImporter().load("stats.csv")
    assert [p.source for p in players] == [row["Source"] for row in rows]


@pytest.mark.parametrize("key", [None, "  "])
def test_missing_key(key, monkeypatch, capsys):
    monkeypatch.delenv("FACEIT_API_KEY")
    if key is not None:
        monkeypatch.setenv("FACEIT_API_KEY", key)
    monkeypatch.setattr(
        requests.Session, "request", lambda *a, **k: pytest.fail("HTTP")
    )
    assert main(ARGS) == 2
    assert "FACEIT_API_KEY" in capsys.readouterr().err


def test_secret_argument_rejected_without_echo(capsys):
    assert main([*ARGS, "--api-key", "test-only-token"]) == 2
    assert "test-only-token" not in capsys.readouterr().err


@pytest.mark.parametrize("existing", ["stats.csv", "report.html", "data/faceit_errors.csv"])
def test_preexisting_outputs_require_overwrite(existing, monkeypatch):
    target = Path(existing)
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(b"old")
    monkeypatch.setattr(requests.Session, "request", lambda *a, **k: pytest.fail("HTTP"))
    assert main(ARGS) == 7
    assert target.read_bytes() == b"old"


@pytest.mark.parametrize(
    "failure,calls,category",
    [
        (401, 1, "authorization"),
        (403, 1, "authorization"),
        (503, 3, "service"),
        (requests.Timeout, 3, "network"),
        (requests.ConnectionError, 3, "network"),
        (404, 2, "roster"),
        (RuntimeError, 1, "internal"),
    ],
)
def test_failure_never_uses_old_stats(failure, calls, category, monkeypatch, capsys):
    attempts = []

    def fail(*args, **kwargs):
        attempts.append(kwargs)
        if isinstance(failure, type):
            raise failure("Authorization: Bearer test-only-token")
        response = requests.Response()
        response.status_code = failure
        response._content = b'{"detail":"test-only-token"}'
        return response

    monkeypatch.setattr(requests.Session, "request", fail)
    monkeypatch.setattr(
        BalancingApplication, "run", lambda *a: pytest.fail("stale balance")
    )
    stale = b"Nick,SteamID,ELO,KD\nA,S1,1500,1\nB,S2,1400,1\n"
    Path("stats.csv").write_bytes(stale)
    expected = {"authorization": (5, "FACEIT_AUTH_FAILURE"), "network": (6, "FACEIT_SERVICE_FAILURE"),
                "service": (6, "FACEIT_SERVICE_FAILURE"), "roster": (3, "INVALID_ROSTER"),
                "internal": (1, "INTERNAL_ERROR")}[category]
    assert main([*ARGS, "--overwrite", "--json"]) == expected[0]
    assert len(attempts) == calls
    out, err = capsys.readouterr()
    assert category in err
    assert json.loads(out)["error"]["identifier"] == expected[1]
    assert "test-only-token" not in out + err
    assert Path("stats.csv").read_bytes() == stale
    assert not Path("report.html").exists()
    diagnostics = Path("data/faceit_errors.csv")
    assert diagnostics.exists() is (failure == 404)
    if diagnostics.exists():
        assert b"test-only-token" not in diagnostics.read_bytes()


@pytest.mark.parametrize(
    "flag,target",
    [
        ("--stats-output", "roster.csv"),
        ("--output", "roster.csv"),
        ("--stats-output", "event.toml"),
        ("--output", "event.toml"),
        ("--output", "stats.csv"),
        ("--stats-output", "report.html"),
        ("--stats-output", "data/faceit_errors.csv"),
        ("--output", "data/faceit_errors.csv"),
        ("--stats-output", "alias.csv"),
    ],
)
def test_collision_before_http(flag, target, monkeypatch):
    Path("event.toml").write_text("schema_version=1")
    os.link("roster.csv", "alias.csv")
    monkeypatch.setattr(
        requests.Session, "request", lambda *a, **k: pytest.fail("HTTP")
    )
    assert main([*ARGS, "--config", "event.toml", flag, target, "--overwrite"]) == 7
    assert Path("roster.csv").read_text().startswith("Nick,Seed,Team")


def test_incomplete_roster_before_http(monkeypatch, capsys):
    Path("roster.csv").write_text("Nick\nA\n")
    monkeypatch.setattr(
        requests.Session, "request", lambda *a, **k: pytest.fail("HTTP")
    )
    assert main(ARGS) == 3
    assert "roster" in capsys.readouterr().err


@pytest.mark.parametrize("destination", ["stats.csv", "report.html"])
def test_publication_failure(destination, monkeypatch, capsys):
    replace = os.replace

    def interrupt(source, target):
        if Path(target).name == destination:
            raise PermissionError("test publication failure")
        replace(source, target)

    monkeypatch.setattr(os, "replace", interrupt)
    Path("stats.csv").write_bytes(b"old stats")
    Path("report.html").write_bytes(b"old report")
    assert main([*ARGS, "--overwrite", "--json"]) == 7
    document = json.loads(capsys.readouterr().out)
    assert document["error"]["identifier"] == "ARTIFACT_PERMISSION_DENIED"
    assert ("statistics" in document["artifacts"]) is (destination == "report.html")
    assert Path("report.html").read_bytes() == b"old report"
    assert (Path("stats.csv").read_bytes() == b"old stats") is (
        destination == "stats.csv"
    )
    assert sorted(p.name for p in Path.cwd().iterdir()) == [
        "data",
        "report.html",
        "roster.csv",
        "stats.csv",
    ]

def test_invalid_external_response(monkeypatch, capsys):
    def invalid(*args, **kwargs):
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"detail":"test-only-token"}'
        return response

    monkeypatch.setattr(requests.Session, "request", invalid)
    assert main([*ARGS, "--json", "--quiet"]) == 6
    out, err = capsys.readouterr()
    assert json.loads(out)["error"]["identifier"] == "FACEIT_SERVICE_FAILURE"
    assert "test-only-token" not in out + err
