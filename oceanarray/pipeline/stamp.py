"""Mark stage files written before the ``processing_stage`` marker existed.

Such a file is read with a WARNING; ``stamp`` writes the stage its name states (only
``processing_stage`` and ``history``), and never relabels a file.
"""

from pathlib import Path

import netCDF4

from oceanarray import paths
from oceanarray.exceptions import StageError
from oceanarray.history import history_stamp
from oceanarray.paths import PathLike
from oceanarray.pipeline._stage import STAGE_ATTR

_STAGES = (1, 2, 3)


def _parse_stage(path: Path) -> int | None:
    """Return the stage a filename states, or None if it is not a stage file."""
    for stage in _STAGES:
        if path.name.endswith(paths.stage_suffix(stage)):
            return stage
    return None


def stamp_file(path: PathLike, stage: int) -> bool:
    """Write the ``processing_stage`` marker into one stage file, in place.

    Parameters
    ----------
    path : str or pathlib.Path
        A stage file, ``<name>_<serial>_stage<N>.nc``.
    stage : int
        The stage; must equal the ``N`` in the filename.

    Returns
    -------
    bool
        True if written, False if already there.

    Raises
    ------
    oceanarray.exceptions.StageError
        Not a stage file, a different stage, or a different marker already present.
    FileNotFoundError
        *path* does not exist.
    """
    path = Path(path)
    if not path.is_file():
        # netCDF4 append mode would create the file.
        raise FileNotFoundError(f"{path}: no such stage file")
    named = _parse_stage(path)
    if named is None:
        raise StageError(
            f"{path.name} is not a stage file (<name>_<serial>_stage<N>.nc); "
            "refusing to stamp it."
        )
    if named != stage:
        raise StageError(
            f"{path.name} is a stage-{named} file by its name; refusing to "
            f"declare it stage {stage}."
        )
    with netCDF4.Dataset(path, "a") as nc:
        attrs = nc.ncattrs()
        if STAGE_ATTR in attrs:
            marker = int(nc.getncattr(STAGE_ATTR))
            if marker == stage:
                return False
            raise StageError(
                f"{path.name} already carries {STAGE_ATTR} = {marker}; refusing "
                f"to declare it stage {stage}."
            )
        entry = f"{history_stamp()}: processing_stage {stage} declared via stamp"
        history = nc.getncattr("history") if "history" in attrs else ""
        nc.setncattr(STAGE_ATTR, stage)
        nc.setncattr("history", f"{history}; {entry}" if history else entry)
    return True
