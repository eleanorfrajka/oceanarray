"""Find a mooring's calibration dips: the caldip file for each end, and which end a cast is.

The YAML ``caldip:`` names ``deployment`` and ``recovery`` as ``{cruise, cast}``, so the ends
may come from different cruises; one dip is ordinary. caldip never pairs dips; this does.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import xarray as xr

from oceanarray import _deprecated
from oceanarray.paths import PathLike, is_path_component
from oceanarray.pipeline.calibration.caldip import CALDIP_SUFFIX, CaldipError

#: The two ends of a deployment, as the YAML names them, and the role each dip plays.
DIP_ENDS: dict[str, str] = {"deployment": "pre", "recovery": "post"}


def caldip_root(
    block: Mapping[str, Any],
    *,
    caldip_dir: PathLike | None = None,
    yaml_dir: PathLike | None = None,
) -> Path | None:
    """Return the caldip output root: *caldip_dir* if given, else the block's ``root`` (relative to *yaml_dir*).

    Parameters
    ----------
    block : Mapping
        The mooring YAML's ``caldip:`` block.
    caldip_dir : str, os.PathLike or None, optional
        The run-time root; wins over the YAML.
    yaml_dir : str, os.PathLike or None, optional
        The folder holding the mooring YAML.

    Returns
    -------
    pathlib.Path or None
        The root, or ``None`` when neither is given.
    """
    if caldip_dir is not None:
        return Path(caldip_dir)
    root = block.get("root")
    if not root:
        return None
    root = Path(root)
    if not root.is_absolute() and yaml_dir is not None:
        root = Path(yaml_dir) / root
    return root


def caldip_path(root: PathLike, cruise: str, cast: str) -> Path | None:
    """Return the ``{cast}_caldip.nc`` for one dip beneath a caldip root, or ``None``.

    Looked for at ``<root>/<cruise>/`` first, then anywhere beneath with ``cruise`` in the path.

    Parameters
    ----------
    root : str or os.PathLike
        The caldip output root.
    cruise : str
        The cruise, as the YAML names it.
    cast : str
        The cast name, e.g. ``"castM4"``.

    Returns
    -------
    pathlib.Path or None
        The file, or ``None`` when there is none.

    Raises
    ------
    CaldipError
        *cruise* or *cast* is not a single name, or several files match.
    """
    for label, value in (("cruise", cruise), ("cast", cast)):
        if not is_path_component(value):
            msg = f"caldip {label} {value!r} must be a single folder or file name"
            raise CaldipError(msg)
    root = Path(root)
    name = f"{cast}{CALDIP_SUFFIX}"
    direct = root / cruise / name
    if direct.is_file():
        return direct
    matches = sorted(p for p in root.rglob(name) if cruise in p.relative_to(root).parts)
    if len(matches) > 1:
        listed = ", ".join(str(m) for m in matches)
        msg = f"{name} for cruise {cruise!r} is ambiguous beneath {root}: {listed}"
        raise CaldipError(msg)
    return matches[0] if matches else None


def caldip_ends(
    block: Mapping[str, Any],
    *,
    caldip_dir: PathLike | None = None,
    yaml_dir: PathLike | None = None,
) -> dict[str, Path | None]:
    """Return ``{end: path or None}`` for each end the ``caldip:`` block names.

    Parameters
    ----------
    block : Mapping
        The mooring YAML's ``caldip:`` block.
    caldip_dir : str, os.PathLike or None, optional
        The run-time root; wins over ``root``.
    yaml_dir : str, os.PathLike or None, optional
        The folder holding the mooring YAML.

    Returns
    -------
    dict
        ``{"deployment": path, "recovery": path}``; ``None`` where no file is found.

    Raises
    ------
    CaldipError
        No root, or an ambiguous file.
    """
    root = caldip_root(block, caldip_dir=caldip_dir, yaml_dir=yaml_dir)
    if root is None:
        msg = "no caldip root: give caldip.root in the YAML or caldip_dir="
        raise CaldipError(msg)
    return {
        end: caldip_path(root, block[end]["cruise"], block[end]["cast"])
        for end in DIP_ENDS
        if end in block
    }


def cast_time(cast: xr.Dataset) -> pd.Timestamp:
    """Return the time of a cast: the midpoint of its earliest and latest bottle stops.

    Parameters
    ----------
    cast : xarray.Dataset
        A cast from :func:`~oceanarray.pipeline.calibration.caldip.read_caldip_cast`.

    Returns
    -------
    pandas.Timestamp
        The midpoint of the earliest and latest stop times.
    """
    times = pd.to_datetime(np.asarray(cast["time"].values).ravel())
    times = times[~times.isna()]
    if times.empty:
        msg = f"{cast.attrs.get('cast_id', 'cast')}: no stop times"
        raise CaldipError(msg)
    return times.min() + (times.max() - times.min()) / 2


def assign_dip_role(
    cast_time: Any, deployment_time: Any, recovery_time: Any
) -> str | None:
    """Classify a cast as the pre- or post-deployment dip for an instrument.

    The role belongs to the (instrument, deployment) pair, so it comes from times, not the file.

    Parameters
    ----------
    cast_time : Any
        The cast time.
    deployment_time : Any
        The instrument's deployment time.
    recovery_time : Any
        The instrument's recovery time.

    Returns
    -------
    str or None
        ``"pre"``, ``"post"``, or ``None`` during deployment or with a missing time.
    """
    try:
        t = pd.Timestamp(cast_time)
        start = pd.Timestamp(deployment_time)
        end = pd.Timestamp(recovery_time)
    except (TypeError, ValueError):
        return None
    if any(pd.isna(x) for x in (t, start, end)):
        return None
    # A time without a timezone is UTC; one with a timezone is converted to UTC, not relabelled.
    t, start, end = (
        x.tz_convert("UTC").tz_localize(None) if x.tzinfo else x
        for x in (t, start, end)
    )
    if t < start:
        return "pre"
    if t > end:
        return "post"
    return None


#: Released name now ending ``_path``: it still imports, warning, until 0.8.0.
__getattr__ = _deprecated.moved_names(__name__, {"caldip_file": lambda: caldip_path})
