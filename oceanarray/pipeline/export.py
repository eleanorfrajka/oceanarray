"""The ``export`` verb: a mooring's stage-3 files and grid as OceanSITES 1.4 files."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from os import PathLike
from pathlib import Path
from typing import Any

import xarray as xr

from oceanarray import _deprecated
from oceanarray import mooring as _mooring
from oceanarray.exceptions import MooringError
from oceanarray.mooring.instruments import instrument_entries
from oceanarray.paths import Paths, product_file, safe_serial, stage_file
from oceanarray.pipeline.oceansites import (
    OceanSitesError,
    oceansites_filename,
    to_oceansites,
)
from oceanarray.writers import write

logger = logging.getLogger(__name__)

#: Errors that leave one file out rather than stopping the export: a dataset that
#: cannot be converted, a file that exists (without ``overwrite``), a file that
#: cannot be read, or a value in it that cannot be parsed.
_SKIPPABLE = (OceanSitesError, FileExistsError, OSError, KeyError, ValueError)


def _read_array_dict(given: str | PathLike | Mapping | None) -> Mapping:
    """Return the parsed ``*.array.yaml`` at *given* ({} for None; a mapping, which the deprecated ``array=`` takes, as it is)."""
    if given is None:
        return {}
    if isinstance(given, Mapping):
        return given
    return _mooring.load_array(given)


def _put(out: xr.Dataset, target: Path, *, force: bool, dry_run: bool) -> Path:
    """Write *out* under its OceanSITES name in *target*, or only name it on a dry run."""
    path = target / oceansites_filename(out)
    if dry_run:
        if path.exists() and not force:
            raise FileExistsError(f"{path} exists (use force=True / --force)")
        return path
    return write(out, path, overwrite=force)


def _export_instruments(
    mooring_dict: Mapping, folder: Path, target: Path, array_dict: Mapping, **put: bool
) -> tuple[list[Path], list[str]]:
    """Export each instrument's stage-3 file; return the files written and the ones left out."""
    name = mooring_dict["name"]
    written: list[Path] = []
    left_out: list[str] = []
    for entry in instrument_entries(mooring_dict):
        if entry.get("skip"):
            continue
        serial = safe_serial(entry.get("serial"))
        path = stage_file(
            folder,
            mooring_name=name,
            instrument=str(entry.get("instrument")),
            serial=serial,
            stage=3,
        )
        if not path.exists():
            left_out.append(f"{serial}: no stage-3 file ({path.name})")
            continue
        try:
            with xr.open_dataset(path) as ds:
                out = to_oceansites(
                    ds.load(),
                    mooring_dict,
                    array_dict=array_dict,
                    source_file=path.name,
                )
            written.append(_put(out, target, **put))
        except _SKIPPABLE as e:
            # One instrument that cannot be exported does not stop the others.
            left_out.append(f"{serial}: {e}")
    return written, left_out


def _export_grid(
    mooring_dict: Mapping, folder: Path, target: Path, array_dict: Mapping, **put: bool
) -> tuple[list[Path], list[str]]:
    """Export the mooring's grid, when it exists; return the file written or why not."""
    name = mooring_dict["name"]
    grid_path = product_file(folder, mooring_name=name, product="grid")
    if not grid_path.exists():
        return [], []
    stack_path = product_file(folder, mooring_name=name, product="stack")
    stack = xr.open_dataset(stack_path) if stack_path.exists() else None
    try:
        with xr.open_dataset(grid_path) as g:
            out = to_oceansites(
                g.load(),
                mooring_dict,
                array_dict=array_dict,
                stack=stack,
                source_file=grid_path.name,
            )
        return [_put(out, target, **put)], []
    except _SKIPPABLE as e:
        return [], [f"grid: {e}"]
    finally:
        if stack is not None:
            stack.close()


def export(
    mooring_path: str | PathLike | None = None,
    paths: Paths | None = None,
    *,
    array_path: str | PathLike | None = None,
    grid: bool = True,
    force: bool = False,
    dry_run: bool = False,
    mooring: str | PathLike | Mapping[str, Any] | None = None,
    mooring_dir: PathLike | None = None,
    out_dir: PathLike | None = None,
    array: str | PathLike | Mapping | None = None,
    overwrite: bool | None = None,
) -> list[Path]:
    """Write a mooring's stage-3 files and grid as OceanSITES 1.4 files.

    Each stage-3 file becomes a deployment data file and the grid a gridded file
    (:func:`oceanarray.pipeline.oceansites.to_oceansites`). An instrument that is missing
    or cannot be converted is reported and left out.

    Parameters
    ----------
    mooring_path : str or os.PathLike
        The ``*.mooring.yaml``, with ``platform_code``.
    paths : oceanarray.Paths
        Stage-3 files and grid in ``mooring_dir(name)``, output in ``export_dir``.
    array_path : str, os.PathLike or None, optional
        The ``*.array.yaml`` (``site_code``, ``project``).
    grid : bool, optional
        Also write the grid, when it exists.
    force : bool, optional
        Replace existing files.
    dry_run : bool, optional
        Write nothing; return what would be written.
    mooring : str or os.PathLike or Mapping, optional
        Deprecated name of *mooring_path*; removed in 0.8.0.
    mooring_dir, out_dir : os.PathLike, optional
        Deprecated folders (*out_dir* default ``<mooring_dir>/oceansites``), used without
        *paths*; removed in 0.8.0.
    array : str, os.PathLike or Mapping, optional
        Deprecated name of *array_path* (also takes the parsed array YAML); removed in 0.8.0.
    overwrite : bool, optional
        Deprecated name of *force*; removed in 0.8.0.

    Returns
    -------
    list of pathlib.Path
        The files written, instruments first, then the grid.

    Raises
    ------
    oceanarray.exceptions.MooringError
        Unloadable mooring YAML, a missing folder, or nothing exported.
    oceanarray.pipeline.oceansites.OceanSitesError
        No usable ``platform_code`` or deployment code.
    TypeError
        *paths* is not a Paths, or *array_path* is a mapping.

    Examples
    --------
    >>> import oceanarray as oa
    >>> paths = oa.Paths.from_file("paths.yaml")  # doctest: +SKIP
    >>> oa.export(paths.mooring_path("M2_2016"), paths)  # doctest: +SKIP
    """
    from oceanarray.pipeline import resolve_verb_call
    from oceanarray.pipeline.oceansites import deployment_code, platform_code

    renamed = {
        "oceanarray.export(mooring=)": mooring,
        "oceanarray.export(array=)": array,
        "oceanarray.export(overwrite=)": overwrite,
    }
    force = bool(
        _deprecated.resolve_keyword(
            "oceanarray.export(overwrite=)", force or None, overwrite, quiet=True
        )
    )
    mooring_path = _deprecated.resolve_keyword(
        "oceanarray.export(mooring=)",
        mooring_path,
        mooring,
        required="mooring_path",
        quiet=True,
    )
    if isinstance(array_path, Mapping):
        raise TypeError(
            "export() array_path= takes the *.array.yaml path, not a mapping"
        )
    # The deprecated array= may still be the parsed array YAML.
    array_given = _deprecated.resolve_keyword(
        "oceanarray.export(array=)", array_path, array, quiet=True
    )
    mooring_dict, _, paths, _ = resolve_verb_call(
        "export",
        mooring_path,
        paths,
        {"mooring_dir": mooring_dir, "out_dir": out_dir},
        lambda name, folder: Paths.from_mooring_dir(
            name, folder, export_dir=out_dir or folder / "oceansites"
        ),
        renamed=[k for k, v in renamed.items() if v is not None],
    )
    # Fail before any file is opened if the mooring YAML cannot name the files.
    platform_code(mooring_dict)
    deployment_code(mooring_dict)
    array_dict = _read_array_dict(array_given)
    name = mooring_dict["name"]
    folder = paths.mooring_dir(name)
    if not folder.is_dir():
        raise MooringError(f"Mooring directory not found: {folder}")
    if paths.export_dir is None:
        raise MooringError(
            f"{name}: no export_dir given; set export_dir in the paths file "
            "(paths.yaml) or Paths(export_dir=...)."
        )
    target = paths.export_dir

    put = {"force": force, "dry_run": dry_run}
    written, left_out = _export_instruments(
        mooring_dict, folder, target, array_dict, **put
    )
    if grid:
        grid_written, grid_left_out = _export_grid(
            mooring_dict, folder, target, array_dict, **put
        )
        written += grid_written
        left_out += grid_left_out

    for item in left_out:
        logger.warning("export %s: left out %s", name, item)
    if not written:
        raise MooringError(f"export {name}: nothing exported ({'; '.join(left_out)})")
    return written
