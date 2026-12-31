import json
import os
from pathlib import Path

import pytest

from application.tournament_operator import TournamentDiagnostic, parse_best_of
from cs2_balancer_cli import main
from models.lan_match import BestOf
from tests.integration.test_tournament_folder_import import write_map


def invoke(root, output, *flags, capsys):
    code = main(
        [
            "tournament-report",
            "--input",
            str(root),
            "--output",
            str(output),
            "--tournament-id",
            "lan",
            "--json",
            *flags,
        ]
    )
    out, err = capsys.readouterr()
    document = json.loads(out)
    assert (
        document["schema_version"] == 1 and document["command"] == "tournament-report"
    )
    return code, document, err


@pytest.mark.parametrize(
    "values",
    [
        ["A"],
        ["=1"],
        [" =3"],
        ["A="],
        ["A=2"],
        ["A=03"],
        ["A=1=3"],
        ["A=1", "A=1"],
        ["A=1", "A=5"],
    ],
)
def test_bad_declarations(values):
    with pytest.raises(TournamentDiagnostic) as exc:
        parse_best_of(values)
    assert exc.value.diagnostic.name == "INVALID_BEST_OF"


def test_exact_declarations():
    assert parse_best_of(["É=1", "é=3", " Final =5"]) == {
        "É": BestOf.BO1,
        "é": BestOf.BO3,
        " Final ": BestOf.BO5,
    }


@pytest.mark.parametrize("accept", [False, True])
def test_partial_fixture(tmp_path, capsys, accept):
    root = Path(__file__).parents[1] / "fixtures" / "lan_tournament_acceptance"
    output = tmp_path / "report.html"
    flags = [
        "--best-of",
        "group-a=1",
        "--best-of",
        "group-b=1",
        "--best-of",
        "semifinal=3",
        "--best-of",
        "final=5",
        "--quiet",
    ]
    if accept:
        flags.append("--allow-partial")
    code, doc, err = invoke(root, output, *flags, capsys=capsys)
    assert code == (0 if accept else 4) and doc["status"] == "partial"
    assert doc["result"] == dict(
        valid_maps=7, accepted_series=4, invalid_files=1, duplicates=1, series_issues=0
    )
    assert doc["artifacts"]["html"] == str(output) and output.is_file()
    if not accept:
        assert doc["error"]["identifier"] == "PARTIAL_RESULT_NOT_ACCEPTED"
    assert err and "steamid64" not in err


def test_duplicate_only_and_deterministic(tmp_path, capsys):
    root, output = tmp_path / "lan", tmp_path / "report.html"
    write_map(root / "A" / "1.csv")
    write_map(root / "B" / "2.csv")
    flags = ["--best-of", "A=3", "--title", "<unsafe>", "--quiet"]
    code, doc, err = invoke(root, output, *flags, capsys=capsys)
    assert code == 0 and doc["status"] == "success" and not err
    assert doc["result"]["duplicates"] == doc["result"]["valid_maps"] == 1
    original = output.read_bytes()
    assert b"&lt;unsafe&gt;" in original
    assert invoke(root, output, *flags, capsys=capsys)[0] == 7
    assert invoke(root, output, "--overwrite", *flags, capsys=capsys)[0] == 0
    assert original == output.read_bytes()


@pytest.mark.parametrize("flags", [[], ["--best-of", "A=1"]])
def test_pending_series(tmp_path, capsys, flags):
    root, output = tmp_path / "lan", tmp_path / "report.html"
    for n in range(2):
        write_map(root / "A" / f"{n}.csv", mapnumber=n)
    code, doc, err = invoke(root, output, "--verbose", *flags, capsys=capsys)
    assert code == 4 and "Importing" in err
    assert doc["result"]["accepted_series"] == 0 and doc["result"]["valid_maps"] == 2
    assert doc["result"]["series_issues"] == 1 and "player-0" in output.read_text(
        encoding="utf8"
    )


def test_input_errors(tmp_path, capsys):
    root, output = tmp_path / "lan", tmp_path / "report.html"
    code, doc, _ = invoke(root, output, capsys=capsys)
    assert code == 3 and doc["error"]["identifier"] == "INVALID_TOURNAMENT_DIRECTORY"
    assert "result" not in doc
    root.mkdir()
    for flags, code, ident in [
        ([], 3, "NO_VALID_MAPS"),
        (["--best-of", "a=5"], 2, "INVALID_BEST_OF"),
        (["--quiet", "--verbose"], 2, "INVALID_ARGUMENT"),
    ]:
        actual, doc, _ = invoke(root, output, *flags, capsys=capsys)
        assert actual == code and doc["error"]["identifier"] == ident
        if ident == "NO_VALID_MAPS":
            assert doc["result"]["valid_maps"] == 0
        else:
            assert "result" not in doc
        assert doc["status"] == "error" and not output.exists()


@pytest.mark.parametrize("kind", ["inside", "hardlink", "symlink"])
def test_protected_output(kind, tmp_path, capsys):
    root = tmp_path / "lan"
    source = root / "A" / "1.csv"
    write_map(source)
    original = source.read_bytes()
    output = tmp_path / "alias.html"
    if kind == "inside":
        output = root / "A" / "new.html"
    elif kind == "hardlink":
        os.link(source, output)
    else:
        try:
            output.symlink_to(source)
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            pytest.skip(f"Windows lacks symbolic link privilege: {exc}")
    code, doc, _ = invoke(root, output, "--overwrite", capsys=capsys)
    assert code == 7 and doc["error"]["identifier"] == "ARTIFACT_COLLISION"
    assert source.read_bytes() == original and not doc["artifacts"]


@pytest.mark.parametrize(
    "failure,code,identifier",
    [
        (OSError, 7, "ARTIFACT_PUBLICATION_FAILURE"),
        (KeyboardInterrupt, 130, "INTERRUPTED"),
        (RuntimeError, 1, "INTERNAL_ERROR"),
    ],
)
def test_failed_export_preserves_original(
    tmp_path, capsys, monkeypatch, failure, code, identifier
):
    root, output = tmp_path / "lan", tmp_path / "report.html"
    write_map(root / "A" / "1.csv")
    output.write_bytes(b"old")

    def fail(self, report, path):
        path.write_bytes(b"incomplete")
        raise failure("secret")

    monkeypatch.setattr("exporters.tournament_html.TournamentHtmlExporter.export", fail)
    actual, doc, err = invoke(root, output, "--overwrite", capsys=capsys)
    assert (
        actual == code
        and doc["error"]["identifier"] == identifier
        and "secret" not in err
    )
    assert output.read_bytes() == b"old" and set(tmp_path.iterdir()) == {root, output}


def test_relative_output_outside_tournament(tmp_path, capsys):
    root = tmp_path / "lan"
    write_map(root / "A" / "1.csv")
    code, doc, _ = invoke(
        root, root / ".." / "result.html", "--best-of", "A=1", capsys=capsys
    )
    assert (
        code == 0
        and Path(doc["artifacts"]["html"]).resolve() == tmp_path / "result.html"
    )


def test_invalid_only_preserves_existing_report(tmp_path, capsys):
    root = tmp_path / "lan"
    series = root / "bad"
    series.mkdir(parents=True)
    (series / "map.csv").write_text("private-column\nprivate-value\n")
    output = tmp_path / "report.html"
    output.write_bytes(b"previous")
    code, doc, err = invoke(
        root, output, "--allow-partial", "--overwrite", capsys=capsys
    )
    assert code == 3 and doc["result"]["invalid_files"] == 1
    assert doc["error"]["identifier"] == "NO_VALID_MAPS" and doc["artifacts"] == {}
    assert "private" not in err + json.dumps(doc)
    assert output.read_bytes() == b"previous"
