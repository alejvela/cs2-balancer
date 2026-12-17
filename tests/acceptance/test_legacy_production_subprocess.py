"""Run the legacy script with its own defaults and a transport-only FACEIT double."""

import csv
import os
import subprocess
import sys
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


class ReportTeams(HTMLParser):
    """Read the rendered team cards in document order."""

    def __init__(self):
        super().__init__()
        self.mode = None
        self.teams = {}
        self.team = None
        self.identity = False
        self.name = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if "data-report-mode" in attrs:
            self.mode = attrs["data-report-mode"]
        if tag == "article" and "data-team-index" in attrs:
            self.team = int(attrs["data-team-index"])
            assert self.team not in self.teams
            self.teams[self.team] = []
        if tag == "div" and attrs.get("class") == "team-player-identity":
            self.identity = True
        if tag == "strong" and self.identity:
            self.name = True

    def handle_data(self, data):
        if self.name:
            self.teams[self.team].append(data.strip())

    def handle_endtag(self, tag):
        if tag == "strong" and self.name:
            self.name = self.identity = False
        if tag == "article":
            self.team = None


@pytest.mark.parametrize(
    "credential", [False, True], ids=["missing-key", "preassigned"]
)
def test_python_main_with_production_defaults(tmp_path, credential):
    data = tmp_path / "data"
    data.mkdir()
    roster = [(f"Player{i:02}", i % 4 + 1) for i in range(20)]
    with (data / "players.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["Nick", "Team"])
        writer.writerows(roster)

    (tmp_path / "sitecustomize.py").write_text(
        "import sys\n"
        "def audit(event, args):\n"
        "    if event == 'socket.connect': raise AssertionError('Network prohibited')\n"
        "sys.addaudithook(audit)\n"
        "import requests\n"
        "from tests.integration.faceit_http_double import faceit_request\n"
        "requests.Session.request = faceit_request\n",
        encoding="utf-8",
    )
    env = dict(
        os.environ,
        PYTHONPATH=os.pathsep.join(map(str, (tmp_path, ROOT))),
        PYTHONIOENCODING="utf-8",
    )
    env.pop("COV_CORE_SOURCE", None)
    if credential:
        env["FACEIT_API_KEY"] = "test-only-token"
    else:
        env.pop("FACEIT_API_KEY", None)
    result = subprocess.run(
        [sys.executable, str(ROOT / "main.py")],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    )
    assert not result.stderr
    report_path = tmp_path / "output" / "lan_report.html"
    if not credential:
        assert result.returncode == 1
        assert result.stdout.splitlines() == [
            "",
            "ERROR: La variable de entorno FACEIT_API_KEY no está definida.",
        ]
        assert not report_path.exists() and not (data / "players_stats.csv").exists()
        return

    assert result.returncode == 0, result.stdout
    headings = [
        line
        for line in result.stdout.splitlines()
        if line
        in {
            "IMPORTACIÓN DE JUGADORES DESDE FACEIT",
            "EQUIPOS PREASIGNADOS EVALUADOS",
            "LAN CS2 TEAM BALANCER",
            "DESGLOSE DEL OBJECTIVE ENGINE",
        }
    ]
    assert headings == [
        "IMPORTACIÓN DE JUGADORES DESDE FACEIT",
        "EQUIPOS PREASIGNADOS EVALUADOS",
        "LAN CS2 TEAM BALANCER",
        "DESGLOSE DEL OBJECTIVE ENGINE",
    ]
    with (data / "players_stats.csv").open(encoding="utf-8-sig", newline="") as file:
        assert [
            (row["Nick"], int(row["Team"])) for row in csv.DictReader(file)
        ] == roster
    report = ReportTeams()
    report.feed(report_path.read_text(encoding="utf-8"))
    report.close()
    assert report.mode == "preassigned" and list(report.teams) == [1, 2, 3, 4]
    for team, players in report.teams.items():
        assert sorted(players) == sorted(
            name for name, assigned in roster if assigned == team
        )
