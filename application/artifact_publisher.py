"""Filesystem publication policy for operator-generated reports and CSVs."""

import os
import stat
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile

from exporters.html_path import html_path


class ArtifactError(Exception):
    """Expected failure preparing or publishing an operator artifact."""


class ArtifactCollision(ArtifactError):
    pass


class ArtifactPermissionError(ArtifactError):
    pass


class ArtifactPublicationError(ArtifactError):
    pass


@contextmanager
def _filesystem_errors(destination):
    try:
        yield
    except PermissionError as error:
        raise ArtifactPermissionError(
            f"permission denied for {destination}: {error}"
        ) from error
    except OSError as error:
        raise ArtifactPublicationError(
            f"cannot publish {destination}: {error}"
        ) from error


def _stat(path, *, follow=True):
    try:
        return path.stat(follow_symlinks=follow)
    except FileNotFoundError:
        return None


@dataclass(frozen=True)
class ArtifactPublisher:
    requested: Path
    protected: dict[str, Path]
    overwrite: bool = False

    def _check(self, destination):
        for candidate in {self.requested, destination}:
            identity = _stat(candidate)
            resolved = candidate.resolve()
            for label, path in self.protected.items():
                protected = _stat(path)
                protected_path = path.resolve()
                if (
                    resolved.is_relative_to(protected_path)
                    or protected_path.is_relative_to(resolved)
                    or (identity and protected and os.path.samestat(identity, protected))
                ):
                    raise ArtifactCollision(
                        f"{candidate} refers to the {label}: {path}"
                    )
        existing = _stat(destination, follow=False)
        if existing:
            if not stat.S_ISREG(existing.st_mode):
                raise ArtifactCollision(f"{destination} is not a regular file")
            if not self.overwrite:
                raise ArtifactCollision(
                    f"{destination} already exists (use --overwrite)"
                )

    @contextmanager
    def stage(self, *, csv=False):
        destination = self.requested if csv else html_path(self.requested)
        with _filesystem_errors(destination):
            self._check(destination)
            destination.parent.mkdir(parents=True, exist_ok=True)
            with NamedTemporaryFile(
                dir=destination.parent, suffix=".csv" if csv else ".html", delete=False
            ) as file:
                temporary = Path(file.name)
        try:
            yield StagedArtifact(self, temporary, destination)
        finally:
            with _filesystem_errors(destination):
                temporary.unlink(missing_ok=True)


@dataclass(frozen=True)
class StagedArtifact:
    policy: ArtifactPublisher
    temporary: Path
    destination: Path

    def export(self, exporter, result):
        with _filesystem_errors(self.destination):
            exporter.export(result=result, output=self.temporary)
        return self.publish()

    def write(self, export, report):
        """Write a report to staging before publishing the complete file."""
        with _filesystem_errors(self.destination):
            export(report, self.temporary)
        return self.publish()

    def publish(self):
        with _filesystem_errors(self.destination):
            self.policy._check(self.destination)
            if self.policy.overwrite:
                os.replace(self.temporary, self.destination)
            else:
                try:
                    os.link(self.temporary, self.destination)
                except FileExistsError as error:
                    raise ArtifactCollision(
                        f"{self.destination} already exists"
                    ) from error
        return self.destination
