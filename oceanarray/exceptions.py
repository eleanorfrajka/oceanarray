"""Exception types for oceanarray: every user-input error derives from :class:`OceanarrayError`.

Each keeps its built-in base (``ValueError`` ...); a package bug raises a plain built-in error.
"""

from typing import NamedTuple


class ValidationIssue(NamedTuple):
    """A single validation finding with a severity level and human-readable message."""

    level: str  # "ERROR" or "WARNING"
    message: str


class OceanarrayError(Exception):
    """Base class of the errors oceanarray raises."""


class MooringError(OceanarrayError, ValueError):
    """Raised when a mooring YAML fails validation, carrying every finding.

    Parameters
    ----------
    message : str
        A human-readable summary of why the mooring YAML was rejected.
    issues : list of ValidationIssue, optional
        The validation findings (errors and warnings); default empty.
    """

    def __init__(
        self, message: str, issues: list[ValidationIssue] | None = None
    ) -> None:
        super().__init__(message)
        self.issues: list[ValidationIssue] = list(issues) if issues else []


class StageError(OceanarrayError, ValueError):
    """Raised when a dataset is at the wrong processing stage for the step requested."""


class ReaderError(OceanarrayError, ValueError):
    """Raised when a reader cannot read a file: unknown format, missing header, column or time."""
