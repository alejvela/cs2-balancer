"""Public tournament API behavior outside the operator CLI."""

import pytest

from application.tournament_report import generate_tournament_report
from importers.tournament_folder import TournamentFolderError


def test_empty_event_returns_actual_html_path_and_replaces_existing_report(tmp_path):
    root = tmp_path / "event"
    root.mkdir()
    target = tmp_path / "reports" / "event.txt"
    for title in ("First edition", "Second edition"):
        path = generate_tournament_report(
            str(root), target, best_of_by_series={}, tournament_id="lan", title=title
        )
        assert path == target.with_suffix(".html")
        assert title in path.read_text(encoding="utf-8")
    assert "First edition" not in path.read_text(encoding="utf-8")
    assert not target.exists()


def test_missing_event_fails_before_writing(tmp_path):
    output = tmp_path / "event.html"
    with pytest.raises(TournamentFolderError):
        generate_tournament_report(
            tmp_path / "missing", output, best_of_by_series={}, tournament_id="lan"
        )
    assert not output.exists()
