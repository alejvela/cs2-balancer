import multiprocessing
import os
from pathlib import Path

import pytest

from application.artifact_publisher import (
    ArtifactCollision,
    ArtifactPermissionError,
    ArtifactPublicationError,
    ArtifactPublisher,
)

HTML = "<html>completo</html>"


class Renderer:
    def export(self, *, result, output):
        output.write_text(result, encoding="utf-8")


@pytest.mark.parametrize(
    "name", ["informe", "informe.csv", "informe.html", "informe.HTML"]
)
def test_publish_replace_and_preserve(tmp_path, name):
    requested = tmp_path / "Sesión LAN" / name
    policy = ArtifactPublisher(requested, {})
    final = requested.with_suffix(".HTML" if name.endswith(".HTML") else ".html")
    with policy.stage() as artifact:
        assert not final.exists()
        assert artifact.export(Renderer(), HTML) == final
    with pytest.raises(ArtifactCollision), policy.stage():
        pytest.fail("conflict reached workflow")
    with ArtifactPublisher(requested, {}, True).stage() as artifact:
        assert final.read_text("utf-8") == HTML
        artifact.export(Renderer(), HTML.upper())
    assert list(final.parent.iterdir()) == [final]
    assert final.read_text("utf-8") == HTML.upper()


@pytest.mark.parametrize(
    "alias", ["relative", "absolute", "normalized", "symlink", "hardlink"]
)
def test_protected_paths(tmp_path, monkeypatch, alias):
    monkeypatch.chdir(tmp_path)
    source = Path("protected.html")
    source.write_bytes(b"original")
    Path("sub").mkdir()
    candidate = {
        "relative": Path("protected.csv"),
        "absolute": source.absolute(),
        "normalized": Path("sub/../protected.html"),
    }.get(alias, Path("alias.html"))
    if alias == "hardlink":
        os.link(source, candidate)
    if alias == "symlink":
        try:
            candidate.symlink_to(source)
        except OSError as error:
            if getattr(error, "winerror", None) != 1314:
                raise
            pytest.skip(f"Windows lacks symbolic link privilege: {error}")
    with (
        pytest.raises(ArtifactCollision),
        ArtifactPublisher(candidate, {"input CSV": source}, True).stage(),
    ):
        pytest.fail("protected path accepted")
    assert source.read_bytes() == b"original"


@pytest.mark.parametrize(
    "failure,expected",
    [
        ("render", RuntimeError),
        ("replace", ArtifactPublicationError),
        ("link", ArtifactPublicationError),
        ("permission", ArtifactPermissionError),
    ],
)
def test_failure_cleanup(tmp_path, monkeypatch, failure, expected):
    target = tmp_path / "report.html"
    if failure != "link":
        target.write_bytes(b"old")

    def fail(*args, **kwargs):
        if failure == "render":
            kwargs["output"].write_bytes(b"partial")
            raise RuntimeError("render failed")
        if failure == "permission":
            raise PermissionError("denied")
        raise OSError("filesystem failed")

    renderer = Renderer()
    if failure == "render":
        monkeypatch.setattr(renderer, "export", fail)
    elif failure == "permission":
        monkeypatch.setattr("application.artifact_publisher.NamedTemporaryFile", fail)
    else:
        monkeypatch.setattr(os, failure, fail)
    with (
        pytest.raises(expected),
        ArtifactPublisher(target, {}, failure != "link").stage() as artifact,
    ):
        artifact.export(renderer, HTML)
    if failure == "link":
        assert not list(tmp_path.iterdir())
    else:
        assert list(tmp_path.iterdir()) == [target]
        assert target.read_bytes() == b"old"


def _race(target, barrier, value):
    class ConcurrentRenderer(Renderer):
        def export(self, **kwargs):
            super().export(**kwargs)
            barrier.wait(timeout=30)

    try:
        with ArtifactPublisher(target, {}).stage() as artifact:
            artifact.export(ConcurrentRenderer(), value)
    except ArtifactCollision:
        raise SystemExit(2) from None


def test_two_processes_publish_once(tmp_path):
    ctx = multiprocessing.get_context("spawn")
    target = tmp_path / "winner.html"
    gate = ctx.Barrier(2)
    values = [HTML, HTML.upper()]
    processes = [
        ctx.Process(target=_race, args=(target, gate, value)) for value in values
    ]
    for process in processes:
        process.start()
    for process in processes:
        process.join(45)
    assert sorted(process.exitcode for process in processes) == [0, 2]
    assert target.read_text("utf-8") in values
    assert list(tmp_path.iterdir()) == [target]
