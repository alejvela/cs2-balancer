import pytest

import cs2_balancer_cli as cli


@pytest.mark.parametrize(
    "argv,text",
    [
        (["--help"], "tournament-report"),
        (["balance", "--help"], "Balance a roster"),
        (["tournament-report", "--help"], "Generate a tournament report"),
    ],
)
def test_help(argv, text, capsys):
    assert cli.main(argv) == 0
    out, err = capsys.readouterr()
    assert text in out
    assert not err


@pytest.mark.parametrize(
    "argv,message",
    [
        ([], "required"),
        (["other"], "invalid choice"),
        (["--ver"], "unrecognized arguments"),
        (
            ["balance", "--source", "csv", "--input", "a.csv", "--he"],
            "unrecognized arguments",
        ),
        (["tournament-report", "--input", "data.csv"], "unrecognized arguments"),
        (["balance"], "--source"),
        (["balance", "--source", "csv"], "--input"),
        (["balance", "--source", "unknown"], "invalid choice"),
        (["tournament-report"], "tournament-report is not available yet"),
    ],
)
def test_usage_errors(argv, message, capsys):
    assert cli.main(argv) == 2
    out, err = capsys.readouterr()
    assert not out
    assert "usage:" in err
    assert message in err


def test_version_uses_distribution_metadata(monkeypatch, capsys):
    def version(name):
        assert name == "cs2-balancer"
        return "1.2.3"

    monkeypatch.setattr(cli.metadata, "version", version)
    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out.strip() == "cs2-balancer 1.2.3"


def test_version_without_distribution_metadata(monkeypatch, capsys):
    def missing(name):
        raise cli.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(cli.metadata, "version", missing)
    assert cli.main(["--version"]) == 0
    assert "metadata unavailable" in capsys.readouterr().out


@pytest.mark.parametrize("flag", ["--teams", "--team-size"])
@pytest.mark.parametrize("value", ["0", "-1", "two"])
def test_invalid_team_dimensions(flag, value, capsys):
    assert (
        cli.main(["balance", "--source", "csv", "--input", "stats.csv", flag, value])
        == 2
    )
    assert flag in capsys.readouterr().err


def test_balance_help_documents_options(capsys):
    assert cli.main(["balance", "--help"]) == 0
    help_text = capsys.readouterr().out
    for option in (
        "--source",
        "--input",
        "--output",
        "--mode",
        "--teams",
        "--team-size",
        "--title",
    ):
        assert option in help_text


@pytest.mark.parametrize("flags", [
    ["--global-use-incumbent", "--global-no-incumbent"],
    ["--global-max-nodes", "true"], ["--global-max-nodes", "0"],
    ["--global-max-evaluations", "-1"], ["--global-max-evaluations", "1.5"],
    ["--global-max-seconds", "nan"], ["--global-max-seconds", "1e9999"],
    ["--global-max-seconds", "-0.5"],
])
def test_invalid_global_flags(flags, monkeypatch, capsys):
    monkeypatch.setattr(cli, "_balance", lambda *args: pytest.fail("unexpected workflow"))
    assert cli.main(["balance", "--source", "csv", "--input", "a.csv", *flags]) == 2
    assert "error:" in capsys.readouterr().err
