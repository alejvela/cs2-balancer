"""Version 1 operator diagnostics and exit statuses."""

from enum import Enum, IntEnum


class ExitCode(IntEnum):
    SUCCESS = 0
    INTERNAL_ERROR = 1
    USAGE_OR_CONFIGURATION_ERROR = 2
    INVALID_INPUT = 3
    PARTIAL_RESULT_NOT_ACCEPTED = 4
    FACEIT_AUTH_ERROR = 5
    EXTERNAL_SERVICE_ERROR = 6
    FILESYSTEM_ERROR = 7
    NO_USABLE_RESULT = 8
    INTERRUPTED = 130


class Diagnostic(Enum):
    INVALID_ARGUMENT = (
        ExitCode.USAGE_OR_CONFIGURATION_ERROR,
        "Invalid command arguments.",
    )
    INVALID_CONFIGURATION = (
        ExitCode.USAGE_OR_CONFIGURATION_ERROR,
        "Invalid configuration.",
    )
    MISSING_FACEIT_CREDENTIAL = (
        ExitCode.USAGE_OR_CONFIGURATION_ERROR,
        "Set FACEIT_API_KEY.",
    )
    INVALID_BEST_OF = (
        ExitCode.USAGE_OR_CONFIGURATION_ERROR,
        "Invalid or unknown series BestOf declaration.",
    )
    INVALID_TOURNAMENT_DIRECTORY = (
        ExitCode.INVALID_INPUT,
        "Tournament input must be an existing directory.",
    )
    NO_VALID_MAPS = ExitCode.INVALID_INPUT, "Tournament has no valid maps."
    PARTIAL_RESULT_NOT_ACCEPTED = (
        ExitCode.PARTIAL_RESULT_NOT_ACCEPTED,
        "Partial report published. Use --allow-partial to accept it.",
    )
    INVALID_ROSTER = ExitCode.INVALID_INPUT, "Invalid roster or player statistics."
    FACEIT_AUTH_FAILURE = (
        ExitCode.FACEIT_AUTH_ERROR,
        "FACEIT authentication or authorization failed.",
    )
    FACEIT_SERVICE_FAILURE = (
        ExitCode.EXTERNAL_SERVICE_ERROR,
        "FACEIT network or service failure.",
    )
    ARTIFACT_COLLISION = (
        ExitCode.FILESYSTEM_ERROR,
        "Destination already exists or overlaps a protected path.",
    )
    ARTIFACT_PERMISSION_DENIED = (
        ExitCode.FILESYSTEM_ERROR,
        "Artifact permission denied.",
    )
    ARTIFACT_PUBLICATION_FAILURE = (
        ExitCode.FILESYSTEM_ERROR,
        "Artifact publication failed.",
    )
    FILESYSTEM_FAILURE = ExitCode.FILESYSTEM_ERROR, "Cannot access a required file."
    NO_USABLE_RESULT = (
        ExitCode.NO_USABLE_RESULT,
        "Search completed without usable teams.",
    )
    INTERNAL_ERROR = ExitCode.INTERNAL_ERROR, "Unexpected internal error."
    INTERRUPTED = ExitCode.INTERRUPTED, "Interrupted."

    def error(self, detail=None):
        code, message = self.value
        return {
            "code": int(code),
            "identifier": self.name,
            "message": detail or message,
        }
