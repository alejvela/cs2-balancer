"""Reviewable v0.7 evidence is fixed data, never refreshed by this test."""

import hashlib
import json
from pathlib import Path, PureWindowsPath

import pytest

from tests.acceptance.v08_fingerprint_probe import snapshot

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/v08_fingerprint_evidence.json"


def git_text_sha256(path):
    data = path.read_bytes()
    if b"\r\n" in data:
        # Windows autocrlf can translate the entire blob, but not selected lines.
        assert data.count(b"\r\n") == data.count(b"\n"), path
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def test_approved_evidence_and_fixture_hashes():
    assert git_text_sha256(EVIDENCE) == "5ecaec968e3eb29966d8903b88740ab00082559246cf42e4e0ecbc0c15e1235e"
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    for source in evidence["frozen_sources"]:
        assert git_text_sha256(ROOT / source["path"]) == source["sha256"], source["path"]


def assert_snapshot(actual, expected, path=()):
    if path[:2] == ("production_config", "paths") and len(path) == 3:
        # Evidence keeps the original Windows observations. Compare only path
        # separators portably, retaining exact spelling and all path components.
        assert PureWindowsPath(actual).as_posix() == PureWindowsPath(expected).as_posix()
    elif isinstance(expected, dict):
        assert actual.keys() == expected.keys()
        for key in expected:
            assert_snapshot(actual[key], expected[key], (*path, key))
    elif isinstance(expected, list):
        assert len(actual) == len(expected)
        for left, right in zip(actual, expected, strict=True):
            assert_snapshot(left, right, path)
    elif isinstance(expected, float):
        assert actual == pytest.approx(expected, rel=0, abs=1e-6)
    else:
        assert actual == expected


def test_production_fingerprints_match_reviewed_v08_evidence():
    evidence = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    actual = json.loads(json.dumps(snapshot(), default=str))
    assert_snapshot(actual, evidence["v08"])
    # Every difference from v0.7 must have an individually recorded authorization.
    migrated = evidence["v07"]
    for row in evidence["differences"]:
        assert row["approval"] in {"SCRUM-47", "SCRUM-49"}
        keys = row["path"].strip("/").split("/")
        parent = migrated
        for key in keys[:-1]:
            parent = parent[key]
        assert parent[keys[-1]] == row["before"]
        if row["status"] == "removed":
            del parent[keys[-1]]
        else:
            parent[keys[-1]] = row["after"]
    assert migrated == evidence["v08"]
