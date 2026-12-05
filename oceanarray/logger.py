"""Logging configuration and helpers for the oceanarray processing pipeline."""

import contextlib
import datetime
import functools
import logging
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pandas as pd

from oceanarray import _deprecated
from oceanarray.paths import PathLike

#: The package logger. Modules log through ``logging.getLogger(__name__)`` (e.g.
#: ``oceanarray.pipeline.stack``); those loggers propagate here, where the stage
#: handlers and the console live. A :class:`~logging.NullHandler` keeps library
#: use silent until a caller (or the CLI) configures logging. Its level is lowered
#: only while a handler of its own is attached (:func:`_attach`), then put back.
log = logging.getLogger("oceanarray")
log.addHandler(logging.NullHandler())

#: Level of the console handler a processing stage attaches (``oceanarray -v``: DEBUG).
CONSOLE_LEVEL = logging.INFO


@contextlib.contextmanager
def count_warnings(name: str) -> Iterator[list[logging.LogRecord]]:
    """Collect the WARNING-or-worse records logger *name* logs in the block.

    The records still reach every handler. Child loggers' records are not included.

    Parameters
    ----------
    name : str
        Logger name, e.g. ``"oceanarray.pipeline.stage1"``.

    Yields
    ------
    list of logging.LogRecord
        The warnings so far; ``len()`` is their count.

    Examples
    --------
    >>> import logging
    >>> with count_warnings("oceanarray.example") as warned:
    ...     logging.getLogger("oceanarray.example").warning("odd value")
    >>> len(warned)
    1
    """
    warned: list[logging.LogRecord] = []

    def collect(record: logging.LogRecord) -> bool:
        if record.levelno >= logging.WARNING:
            warned.append(record)
        return True  # never drops the record

    target = logging.getLogger(name)
    target.addFilter(collect)
    try:
        yield warned
    finally:
        target.removeFilter(collect)


def configure_console(level: int | None = None) -> logging.Handler:
    """Attach a console handler (stderr, level-tagged) to the package logger.

    The CLI calls this; the library itself adds only a :class:`~logging.NullHandler`.
    Stderr keeps stdout pipeable. It replaces a handler a prior call attached.

    Parameters
    ----------
    level : int, optional
        The console level; defaults to :data:`CONSOLE_LEVEL`.

    Returns
    -------
    logging.Handler
        The console handler attached.
    """
    for handler in [
        h for h in log.handlers if getattr(h, "_oceanarray_console", False)
    ]:
        _detach(handler)
    console = logging.StreamHandler(sys.stderr)
    console.setLevel(CONSOLE_LEVEL if level is None else level)
    console.setFormatter(logging.Formatter("%(levelname)-7s %(name)s: %(message)s"))
    console._oceanarray_console = True  # type: ignore[attr-defined]  # tag for replacement
    _attach(console)
    return console


def attach_stage_handlers(log_file: PathLike | None) -> list[logging.Handler]:
    """Attach a DEBUG file handler for a processing stage's own log.

    No console handler is added (:func:`configure_console` does that), so a stage never
    doubles console output. Detach with :func:`detach_handlers`.

    Parameters
    ----------
    log_file : str or os.PathLike or None
        The stage log file; None attaches nothing.

    Returns
    -------
    list of logging.Handler
        The handlers attached, for :func:`detach_handlers`.
    """
    if log_file is None:
        return []
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(message)s"))
    _attach(file_handler)
    return [file_handler]


def detach_handlers(handlers: list[logging.Handler]) -> None:
    """Remove and close handlers attached by this module, restoring the package level."""
    for handler in handlers:
        _detach(handler)
        handler.close()


#: The package logger's level before each of its own handlers was attached.
_LEVEL_BEFORE: dict[int, int] = {}


def _attach(handler: logging.Handler) -> None:
    """Add *handler* and lower the package level to reach it (NOTSET counts as DEBUG)."""
    _LEVEL_BEFORE[id(handler)] = log.level
    need = handler.level or logging.DEBUG
    if log.level == logging.NOTSET or log.level > need:
        log.setLevel(need)
    log.addHandler(handler)


def _detach(handler: logging.Handler) -> None:
    """Remove *handler* and put back the package level from before it was attached."""
    log.removeHandler(handler)
    if id(handler) in _LEVEL_BEFORE:
        log.setLevel(_LEVEL_BEFORE.pop(id(handler)))


class StageLog:
    """One stage's log, open for the length of a ``with`` block.

    Calling the instance prints to stdout and appends the line to the log file.

    Parameters
    ----------
    mooring_name : str
        The mooring's name, used in the log filename.
    stage_name : str
        The stage, e.g. ``"stage2"``, used in the log filename.
    mooring_dir : pathlib.Path
        The mooring's own directory; the log goes under it.

    Attributes
    ----------
    file : pathlib.Path
        The log file.
    """

    def __init__(self, mooring_name: str, stage_name: str, mooring_dir: Path) -> None:
        """Choose the log file; nothing is attached until the block is entered."""
        self.file = setup_stage_logging(mooring_name, stage_name, mooring_dir)
        self._handlers: list[logging.Handler] = []

    def __enter__(self) -> "StageLog":
        """Attach the package handlers."""
        self._handlers = attach_stage_handlers(self.file)
        return self

    def __exit__(self, *exc: object) -> None:
        """Detach the package handlers."""
        detach_handlers(self._handlers)
        self._handlers = []

    def __call__(self, *args: Any, **kwargs: Any) -> None:
        """Print to stdout and append to the log file."""
        print(*args, **kwargs)
        with self.file.open("a", encoding="utf-8") as f:
            print(*args, **kwargs, file=f)


def with_stage_handlers(method: Callable) -> Callable:
    """Detach a stage's log handlers (``self._log_handlers``) when *method* returns.

    .. deprecated:: 0.7.0
        Removed in 0.8.0; use :class:`StageLog` as a ``with`` block.
    """
    _deprecated.warn("oceanarray.logger.with_stage_handlers")

    @functools.wraps(method)
    def wrapper(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return method(self, *args, **kwargs)
        finally:
            detach_handlers(getattr(self, "_log_handlers", []))
            self._log_handlers = []

    return wrapper


def load_logging_config() -> dict:
    """Load the global logging configuration from config/logging.yaml.

    Returns
    -------
    dict
        Logging configuration dictionary.

    Raises
    ------
    FileNotFoundError
        If logging.yaml is not found.
    yaml.YAMLError
        If logging.yaml cannot be parsed.
    """
    import yaml

    config_path = Path(__file__).parent / "config" / "logging.yaml"

    if not config_path.exists():
        raise FileNotFoundError(f"Logging config not found: {config_path}")

    with config_path.open() as f:
        config = yaml.safe_load(f)

    return config.get("logging", {})


def setup_stage_logging(mooring_name: str, stage_name: str, proc_dir: PathLike) -> Path:
    """Set up file logging for a processing stage from config/logging.yaml.

    Parameters
    ----------
    mooring_name : str
        Name of the mooring (e.g., 'dsE_1_2018').
    stage_name : str
        Name of the processing stage (e.g., 'stage1', 'stack').
    proc_dir : str or os.PathLike
        Processing directory for the mooring.

    Returns
    -------
    Path
        The log file. Never raises: with no usable config it falls back to
        ``{proc_dir}/processing_logs/{mooring_name}_{timestamp}_{stage_name}.mooring.log``.
    """
    import yaml

    proc_dir = Path(proc_dir)
    try:
        config = load_logging_config()
    except (FileNotFoundError, yaml.YAMLError):
        # Fallback: place logs in processing_logs/ subdir
        log_time = datetime.datetime.now().strftime("%Y%m%dT%H")
        log_dir = proc_dir / "processing_logs"
        log_dir.mkdir(parents=True, exist_ok=True)
        return log_dir / f"{mooring_name}_{log_time}_{stage_name}.mooring.log"

    # Extract configuration values with defaults
    log_directory = config.get("directory", "processing_logs")
    filename_pattern = config.get(
        "filename_pattern", "{mooring_name}_{timestamp}_{stage}.log"
    )
    timestamp_format = config.get("timestamp_format", "%Y%m%dT%H")
    create_directory = config.get("create_directory", True)

    # Generate timestamp
    timestamp = datetime.datetime.now().strftime(timestamp_format)

    # Determine log directory path
    if Path(log_directory).is_absolute():
        # Absolute path specified
        log_dir = Path(log_directory)
    else:
        # Relative path - create within mooring proc directory
        log_dir = proc_dir / log_directory

    # Create directory if requested and it doesn't exist
    if create_directory:
        log_dir.mkdir(parents=True, exist_ok=True)

    # Generate filename using pattern
    filename = filename_pattern.format(
        mooring_name=mooring_name, timestamp=timestamp, stage=stage_name
    )

    return log_dir / filename


def status(kind: str, msg: str, *, char: str = "=") -> None:
    """Log a formatted status line through the package logger.

    Headings and output-kept notes are INFO, an output file is DEBUG, an error is ERROR.

    Parameters
    ----------
    kind : str
        ``"section"`` (heading), ``"instr"`` (sub-heading), ``"file"``, ``"skip"`` (output kept), ``"error"``.
    msg : str
        The text of the line.
    char : str, optional
        Border character for ``"section"`` lines; ``"*"`` marks a mooring run.
    """
    if kind == "section":
        border = char * 3
        log.info("\n%s %s %s", border, msg, border)
    elif kind == "instr":
        log.info("\n--- %s ---", msg)
    elif kind == "file":
        log.debug("Creating output file: %s", msg)
    elif kind == "skip":
        log.info("OUTFILE EXISTS: %s  (use --force to overwrite)", msg)
    elif kind == "error":
        log.error("%s", msg)


def rel_path_text(path: PathLike, root: PathLike) -> str:
    """Return *path* relative to *root* (forward slashes) for display, or its name if not under *root*.

    Parameters
    ----------
    path : str or os.PathLike
        The path to show.
    root : str or os.PathLike
        The folder it is shown relative to.

    Returns
    -------
    str

    Examples
    --------
    >>> from pathlib import Path
    >>> rel_path_text(Path("/proc/m1/report/m1.html"), Path("/proc/m1"))
    'report/m1.html'
    """
    path = Path(path)
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def time_text(value: Any) -> str:
    """Return *value* as ISO-8601 rounded to whole seconds, for log messages (``"NaT"`` if missing).

    Parameters
    ----------
    value : Any
        A timestamp :class:`pandas.Timestamp` accepts.

    Returns
    -------
    str

    Examples
    --------
    >>> import numpy as np
    >>> time_text(np.datetime64("2016-08-11T09:59:59.999996672"))
    '2016-08-11T10:00:00'
    """
    ts = pd.Timestamp(value)
    if pd.isna(ts):
        return "NaT"
    return ts.round("s").isoformat()


#: Released names renamed in 0.7: each still imports, warning, until 0.8.0.
__getattr__ = _deprecated.moved_names(
    __name__,
    {"format_rel_path": lambda: rel_path_text, "format_time": lambda: time_text},
)
