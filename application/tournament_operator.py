"""Operator acceptance and publication policy for tournament reports."""

import os
from pathlib import Path

from application.artifact_publisher import ArtifactPublisher
from application.tournament_report import build_tournament_report
from cli_contract import Diagnostic
from exporters.tournament_html import TournamentHtmlExporter
from importers.tournament_folder import TournamentFolderError, import_tournament_folder
from models.lan_match import BestOf


class TournamentDiagnostic(Exception):
    def __init__(self, diagnostic):
        self.diagnostic = diagnostic
        super().__init__(diagnostic.name)


def parse_best_of(values):
    metadata = {}
    for value in values:
        parts = value.split("=")
        if len(parts) != 2:
            raise TournamentDiagnostic(Diagnostic.INVALID_BEST_OF)
        series, number = parts
        if not series.strip() or series in metadata or number not in ("1", "3", "5"):
            raise TournamentDiagnostic(Diagnostic.INVALID_BEST_OF)
        metadata[series] = BestOf(int(number))
    return metadata


def run_report(args, document):
    metadata = parse_best_of(args.best_of)
    if not args.tournament_id.strip():
        raise TournamentDiagnostic(Diagnostic.INVALID_ARGUMENT)
    try:
        imported = import_tournament_folder(args.input, best_of_by_series=metadata)
    except TournamentFolderError as error:
        raise TournamentDiagnostic(Diagnostic.INVALID_TOURNAMENT_DIRECTORY) from error
    if metadata.keys() - {path.name for path in imported.discovered_series_folders}:
        raise TournamentDiagnostic(Diagnostic.INVALID_BEST_OF)

    document["result"] = {
        "valid_maps": len(imported.imported_files),
        "accepted_series": len(imported.series),
        "invalid_files": len(imported.invalid_files),
        "duplicates": len(imported.skipped_duplicates),
        "series_issues": len(imported.series_issues),
    }
    if not imported.imported_files:
        raise TournamentDiagnostic(Diagnostic.NO_VALID_MAPS)

    protected = {"tournament root": imported.root}
    for path in (
        *imported.discovered_series_folders,
        *(item.path for item in imported.imported_files),
        *(item.path for item in imported.invalid_files),
        *(item.path for item in imported.skipped_duplicates),
    ):
        protected[str(path)] = path
    # Also protect the lexical root when an internal symlink points outside it.
    if Path(os.path.abspath(args.output)).is_relative_to(
        os.path.abspath(imported.root)
    ):
        raise TournamentDiagnostic(Diagnostic.ARTIFACT_COLLISION)
    policy = ArtifactPublisher(args.output, protected, args.overwrite)
    with policy.stage() as artifact:
        report = build_tournament_report(
            imported, tournament_id=args.tournament_id, title=args.title
        )
        destination = artifact.write(TournamentHtmlExporter().export, report)
    document["artifacts"]["html"] = str(destination)
    partial = bool(imported.invalid_files or imported.series_issues)
    document["status"] = "partial" if partial else "success"
    if partial and not args.allow_partial:
        raise TournamentDiagnostic(Diagnostic.PARTIAL_RESULT_NOT_ACCEPTED)
