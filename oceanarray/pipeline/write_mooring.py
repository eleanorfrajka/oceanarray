"""Write one mooring's per-instrument datasets to their stage files.

The counterpart of :func:`~oceanarray.pipeline.read_mooring.read_mooring`: files are named from
each dataset's stamped facts; the byte-level write is :func:`oceanarray.writers.write`.
"""

from collections.abc import Mapping
from pathlib import Path

import xarray as xr

from oceanarray import paths
from oceanarray.exceptions import MooringError
from oceanarray.paths import PathLike
from oceanarray.pipeline._stage import STAGE_ATTR
from oceanarray.writers import write


def write_mooring(
    datasets: Mapping[str, xr.Dataset],
    mooring_dir: PathLike,
    *,
    overwrite: bool = False,
) -> list[Path]:
    """Write per-instrument datasets to ``<mooring_dir>/<instrument>/<name>_<serial>_stage<N>.nc``.

    Names come from each dataset's stamped attributes, so the location is the only argument.

    Parameters
    ----------
    datasets : Mapping of str to xarray.Dataset
        Per-instrument datasets keyed by their ``serial``.
    mooring_dir : pathlib.Path or str
        The mooring's own directory.
    overwrite : bool, optional
        False refuses to replace an existing file.

    Returns
    -------
    list of pathlib.Path
        The paths written, in order.

    Raises
    ------
    oceanarray.exceptions.MooringError
        No ``processing_stage``, or a ``serial`` not matching its key.
    """
    moor_dir = Path(mooring_dir)
    written: list[Path] = []
    for serial, ds in datasets.items():
        stage = ds.attrs.get(STAGE_ATTR)
        if stage is None:
            raise MooringError(
                f"s/n {serial}: the dataset has no '{STAGE_ATTR}' marker; "
                "stamp it before writing."
            )
        ds_serial = paths.safe_serial(ds.attrs.get("serial", ""))
        if ds_serial != serial:
            raise MooringError(
                f"dataset serial {ds_serial!r} does not match its key {serial!r}; "
                "the write would mislabel the file."
            )
        name = ds.attrs.get("mooring_name")
        instr_type = ds.attrs.get("instrument")
        if not name or not instr_type:
            raise MooringError(
                f"s/n {serial}: the dataset is missing "
                f"{'mooring_name' if not name else 'instrument'}; both name the "
                "output file and cannot be defaulted — stamp the dataset first."
            )
        path = paths.stage_file(
            moor_dir,
            mooring_name=name,
            instrument=instr_type,
            serial=serial,
            stage=int(stage),
        )
        written.append(write(ds, path, overwrite=overwrite))
    return written
