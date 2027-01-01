import json
import os
import subprocess
import sys
import tarfile
import tomllib
import venv
from email.parser import BytesParser
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def isolate_subprocess_coverage(monkeypatch):
    # pytest-cov's .pth hook starts child coverage when this key is present.
    # The temporary working directories have no project branch configuration.
    monkeypatch.delenv("COV_CORE_SOURCE", raising=False)


def test_information_commands_are_lightweight(tmp_path):
    probe = """
import sys
sys.path.insert(0, sys.argv[1])
def audit(event, args):
    if event == "import" and args[0].split(".")[0] in {
        "application", "configuration", "importers", "scrapers", "optimizer",
        "scoring", "exporters", "models", "main", "webbrowser", "requests",
    }:
        raise AssertionError(args[0])
    if event in {"socket.connect", "webbrowser.open", "subprocess.Popen"}:
        raise AssertionError(event)
sys.addaudithook(audit)
import cs2_balancer_cli
for command in (["--help"], ["--version"], ["balance", "--help"], ["tournament-report", "--help"]):
    assert cs2_balancer_cli.main(command) == 0
"""
    subprocess.run(
        [sys.executable, "-IB", "-c", probe, str(ROOT)], cwd=tmp_path, check=True
    )
    assert not list(tmp_path.iterdir())


@pytest.fixture(scope="session")
def installed_cli(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("distribution with spaces")
    assert not tmp_path.is_relative_to(ROOT)
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    wheels = tmp_path / "wheels"
    env["PYTHONUTF8"] = "1"
    def build(*args):
        subprocess.run([sys.executable, "-m", "build", "--outdir", wheels, *args],
                       cwd=tmp_path, env=env, check=True)

    build("--sdist", ROOT)
    (sdist,) = wheels.glob("*.tar.gz")
    with tarfile.open(sdist) as archive:
        members = {Path(name).relative_to(sdist.name.removesuffix(".tar.gz")).as_posix()
                   for name in archive.getnames()}
        archive.extractall(tmp_path, filter="data")
    build("--wheel", tmp_path / sdist.name.removesuffix(".tar.gz"))
    (wheel,) = wheels.glob("*.whl")
    with ZipFile(wheel) as archive:
        packaged = set(archive.namelist())
        (metadata,) = (name for name in packaged if name.endswith(".dist-info/METADATA"))
        headers = BytesParser().parsebytes(archive.read(metadata), headersonly=True)
        assert not any("pyyaml" in req.lower() for req in headers.get_all("Requires-Dist", []))
    with (ROOT / "pyproject.toml").open("rb") as stream:
        config = tomllib.load(stream)["tool"]["setuptools"]
    modules = {name + ".py" for name in config["py-modules"]}
    for pattern in config["packages"]["find"]["include"]:
        for directory in ROOT.glob(pattern):
            modules.update(path.relative_to(ROOT).as_posix() for path in directory.rglob("*.py"))
    for files in (members, packaged):
        assert files.isdisjoint({"config.yaml", "core/config.py"})
        assert modules <= files, modules - files
        assert not any(path.split("/")[0] in {"tests", "data", "output", "build", ".env"}
                       for path in files)
    prefix = tmp_path / "installed"
    venv.EnvBuilder(with_pip=True).create(prefix)
    scripts = prefix / ("Scripts" if os.name == "nt" else "bin")
    python = scripts / ("python.exe" if os.name == "nt" else "python")
    command = scripts / ("cs2-balancer.exe" if os.name == "nt" else "cs2-balancer")
    subprocess.run(
        [python, "-m", "pip", "install", str(wheel)],
        cwd=tmp_path,
        env=env,
        check=True,
    )
    subprocess.run([python, "-I", "-c",
                    "import cs2_balancer_cli as c, sys; from pathlib import Path; "
                    "assert Path(c.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())"],
                   cwd=tmp_path, env=env, check=True)
    return command, env


def test_installed_wheel_console_script(tmp_path, installed_cli):
    command, env = installed_cli
    work = tmp_path / "operator with spaces"
    work.mkdir()
    assert not work.is_relative_to(ROOT)
    with (ROOT / "pyproject.toml").open("rb") as project:
        version = tomllib.load(project)["project"]["version"]
    for argv, code, text in (
        (["--version"], 0, f"cs2-balancer {version}"),
        (["--help"], 0, "tournament-report"),
        (["balance", "--help"], 0, "Balance a roster"),
        (["tournament-report", "--help"], 0, "Generate a tournament report"),
        ([], 2, "usage:"),
        (["balance"], 2, "--source"),
        (["tournament-report"], 2, "--tournament-id"),
        (["other"], 2, "invalid choice"),
        (["--ver"], 2, "unrecognized arguments"),
    ):
        result = subprocess.run(
            [command, *argv], cwd=work, env=env, text=True, capture_output=True
        )
        assert result.returncode == code, result.stderr
        assert text in (result.stderr if code else result.stdout)
    assert not list(work.iterdir())
    (work / "stats.csv").write_text(
        "Nick,SteamID,ELO,KD\nAlpha,S1,1600,1.0\nBravo,S2,1400,0.9\n", encoding="utf-8"
    )
    subprocess.run(
        [command, "balance", "--source", "csv", "--input", "stats.csv",
         "--mode", "fast", "--teams", "2", "--team-size", "1", "--title", "Offline LAN"],
        cwd=work, env=env, check=True,
    )
    html = (work / "output" / "lan_report.html").read_text(encoding="utf-8")
    assert all(text in html for text in ("Offline LAN", "Alpha", "Bravo"))
    event = work / "event"
    event.mkdir()
    (event / "stats.csv").write_bytes((work / "stats.csv").read_bytes())
    (event / "lan.toml").write_text(
        'schema_version=1\n[balance]\nsource="csv"\ninput="stats.csv"\n'
        'output="report.html"\nmode="fast"\nteams=2\nteam_size=1\ntitle="TOML LAN"'
    )
    subprocess.run([command, "balance", "--config", "event/lan.toml"], cwd=work, env=env, check=True)
    html = (event / "report.html").read_text(encoding="utf-8")
    assert all(text in html for text in ("TOML LAN", "Alpha", "Bravo"))
    subprocess.run([command, "balance", "--config", event / "lan.toml", "--mode", "stable",
                    "--output", work / "stable report.html"], cwd=work, env=env, check=True)
    invocation = [command, "balance", "--config", "event/lan.toml", "--output", "new report.txt",
                  "--mode", "global", "--global-use-incumbent", "--global-max-nodes", "1"]
    completed = subprocess.run([*invocation, "--json"], cwd=work, env=env, check=True, capture_output=True, text=True)
    summary = json.loads(completed.stdout)["result"]
    assert summary["usable"] and summary["stopped_by_limit"] and not summary["optimality_proven"]
    target = work / "new report.html"
    original = target.read_bytes()
    conflict = subprocess.run([*invocation, "--json"], cwd=work, env=env, capture_output=True, text=True)
    assert conflict.returncode == 7 and "already exists" in conflict.stderr
    assert json.loads(conflict.stdout)["error"]["identifier"] == "ARTIFACT_COLLISION"
    assert target.read_bytes() == original
    subprocess.run([*invocation, "--overwrite", "--title", "Replacement"], cwd=work, env=env, check=True)
    replaced = target.read_text(encoding="utf-8")
    assert "Replacement" in replaced and replaced.rstrip().endswith("</html>")

    # Install only the HTTP double into the subprocess import path, outside the checkout.
    hooks = tmp_path / "hooks"
    hooks.mkdir()
    double = Path(__file__).with_name("faceit_http_double.py").read_text(encoding="utf-8")
    (hooks / "sitecustomize.py").write_text(
        double + "\nimport requests\nrequests.Session.request = faceit_request\n", encoding="utf-8"
    )
    (work / "roster.csv").write_text("Nick,Team\nA,1\nB,2\n")
    subprocess.run(
        [command, "balance", "--source", "faceit", "--input", "roster.csv",
         "--stats-output", "generated.csv", "--output", "online.html",
         "--teams", "2", "--team-size", "1"],
        cwd=work, env=dict(env, PYTHONPATH=str(hooks), FACEIT_API_KEY="test-only-token"), check=True,
    )
    assert "FACEIT" in (work / "generated.csv").read_text(encoding="utf-8-sig")
    assert (work / "online.html").read_text(encoding="utf-8").rstrip().endswith("</html>")

    series = work / "lan" / "opening"
    series.mkdir(parents=True)
    (series / "map.csv").write_bytes((ROOT / "tests/fixtures/match_data_map0_1.csv").read_bytes())
    tournament = [command, "tournament-report", "--input", "lan", "--output", "lan.html",
                  "--tournament-id", "wheel", "--quiet", "--json"]
    partial = subprocess.run(tournament, cwd=work, env=env, capture_output=True, text=True)
    assert partial.returncode == 4 and json.loads(partial.stdout)["status"] == "partial"
    allowed = subprocess.run([*tournament, "--allow-partial", "--overwrite"],
                             cwd=work, env=env, capture_output=True, text=True, check=True)
    assert json.loads(allowed.stdout)["status"] == "partial"
    assert (work / "lan.html").read_text(encoding="utf-8").rstrip().endswith("</html>")
    complete = subprocess.run([*tournament, "--best-of", "opening=1", "--overwrite"],
                              cwd=work, env=env, capture_output=True, text=True, check=True)
    assert json.loads(complete.stdout)["result"]["accepted_series"] == 1 and not complete.stderr
