"""Keep the documented current version aligned with project metadata."""

import re
import tomllib
from pathlib import Path


def test_documented_current_version_matches_project_metadata():
    root = Path(__file__).resolve().parents[2]
    with (root / "pyproject.toml").open("rb") as source:
        version = tomllib.load(source)["project"]["version"]
    readme = (root / "README.md").read_text(encoding="utf-8")
    current = re.search(r"The current release(?: candidate)? is `([^`]+)`", readme)
    assert current is not None, "README must identify the current release/candidate"
    assert current.group(1) == version
    notes = (root / "RELEASE_NOTES.md").read_text(encoding="utf-8")
    assert notes.splitlines()[0].startswith(f"# cs2-balancer v{version} ")

def test_candidate_installation_and_guide_links():
    root = Path(__file__).resolve().parents[2]
    with (root / "pyproject.toml").open("rb") as source:
        version = tomllib.load(source)["project"]["version"]
    docs = root / "docs"
    assert f"cs2_balancer-{version}-py3-none-any.whl" in (docs / "distribution.md").read_text(encoding="utf-8")
    for path in (root / "README.md", docs / "v09_operator_guide.md", docs / "v08_to_v09_migration.md"):
        for target in re.findall(r"\[[^\]]+\]\(([^ )#]+\.md)\)", path.read_text(encoding="utf-8")):
            if "://" not in target:
                assert (path.parent / target).is_file(), target


def test_documented_offline_commands(tmp_path, monkeypatch, capsys):
    import json
    import shlex

    from cs2_balancer_cli import main

    root = Path(__file__).resolve().parents[2]
    guide = (root / "docs/v09_operator_guide.md").read_text(encoding="utf-8")
    commands = re.findall(r"^`{3}bash\n(cs2-balancer [^\n]+)\n`{3}", guide, re.MULTILINE)
    assert len(commands) == 3
    monkeypatch.chdir(tmp_path)
    (tmp_path / "stats.csv").write_text(
        "Nick,SteamID,ELO,KD,Team\n" + "".join(f"P{i},S{i},1500,1.0,{i // 5 + 1}\n" for i in range(20)),
        encoding="utf-8",
    )
    series = tmp_path / "torneo/final"
    series.mkdir(parents=True)
    (series / "map.csv").write_bytes((root / "tests/fixtures/match_data_map0_1.csv").read_bytes())
    for command in commands:
        if "--source faceit" in command:
            continue
        assert main(shlex.split(command)[1:]) == 0
        assert json.loads(capsys.readouterr().out)["schema_version"] == 1
    assert (tmp_path / "report.html").is_file()
    assert (tmp_path / "torneo.html").is_file()
