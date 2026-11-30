"""Exceptions that map to CLI exit codes (specs/06)."""


class ActionTrackError(Exception):
    exit_code = 1


class UsageError(ActionTrackError):
    """Bad arguments or option values: exit 2."""

    exit_code = 2


class RuntimeFailure(ActionTrackError):
    """Operational failure (missing folder/DB, unknown id, Gmail failure): exit 1."""

    exit_code = 1
