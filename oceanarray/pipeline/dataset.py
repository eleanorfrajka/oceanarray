"""xarray conveniences the pipeline stages share."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np
import xarray as xr

#: Grid attributes renamed in 0.7.0, old name to new: grids written by 0.6.x carry
#: the pressure range as ``p_start_dbar`` / ``p_end_dbar``.
OLD_GRID_ATTR_NAMES: dict[str, str] = {
    "p_start_dbar": "pmin_dbar",
    "p_end_dbar": "pmax_dbar",
}


def drop_all_zero_vars(ds: xr.Dataset, prefixes: list[str]) -> xr.Dataset:
    """Drop variables starting with one of *prefixes* whose finite values are all zero (or none).

    Parameters
    ----------
    ds : xr.Dataset
        Dataset to filter.
    prefixes : list of str
        Name prefixes, e.g. ``["amplitude_beam", "analog_input_"]``.

    Returns
    -------
    xr.Dataset
        *ds* without the all-zero prefix-matched variables.
    """
    to_drop = []
    for vname in ds.data_vars:
        if not any(vname.startswith(p) for p in prefixes):
            continue
        arr = ds[vname].values
        finite = arr[np.isfinite(arr)] if np.issubdtype(arr.dtype, np.floating) else arr
        if finite.size == 0 or np.all(finite == 0):
            to_drop.append(vname)
    return ds.drop_vars(to_drop) if to_drop else ds


def time_axis(start: np.datetime64, end: np.datetime64, dt_seconds: int) -> np.ndarray:
    """Return the steps of *dt_seconds* that are whole multiples of it within a window.

    Multiples since the Unix epoch, so every deployment of a site shares its steps for ``concat``.

    Parameters
    ----------
    start, end : numpy.datetime64
        The window, both ends included.
    dt_seconds : int
        The step [s].

    Returns
    -------
    numpy.ndarray
        ``datetime64[ns]`` steps; empty when none fits.
    """
    step_ns = int(dt_seconds) * 1_000_000_000
    start_ns = int(np.datetime64(start, "ns").astype(np.int64))
    end_ns = int(np.datetime64(end, "ns").astype(np.int64))
    first_ns = -(-start_ns // step_ns) * step_ns
    # Counted in integers: np.arange sizes its result in floating point, which at
    # nanosecond magnitudes can drop a last step that falls exactly on *end*.
    n = max(0, (end_ns - first_ns) // step_ns + 1)
    return (first_ns + step_ns * np.arange(n, dtype=np.int64)).astype("datetime64[ns]")


def time_step_seconds(ds: xr.Dataset) -> float:
    """Return a file's time step [s]: its ``dt_seconds``, else the median step, else NaN.

    Parameters
    ----------
    ds : xarray.Dataset
        An instrument, stack or grid file with a ``time`` axis.

    Returns
    -------
    float
        The step in seconds, NaN with fewer than two times and no ``dt_seconds``.
    """
    try:
        return float(ds.attrs["dt_seconds"])
    except (KeyError, TypeError, ValueError):
        pass  # absent or not a number: use the time axis
    if "time" not in ds or ds.sizes.get("time", 0) < 2:
        return float("nan")
    steps = np.diff(ds["time"].values) / np.timedelta64(1, "s")
    return float(np.median(steps))


def canonical_grid_attrs(attrs: Mapping[str, Any]) -> dict[str, Any]:
    """Return a copy of grid attributes with :data:`OLD_GRID_ATTR_NAMES` renamed (since 0.7.0) unless taken.

    Parameters
    ----------
    attrs : Mapping
        Global attributes of a grid or site grid, any version.

    Returns
    -------
    dict
        A copy of *attrs* with the old names renamed.
    """
    out = dict(attrs)
    for old, new in OLD_GRID_ATTR_NAMES.items():
        if old in out and new not in out:
            out[new] = out.pop(old)
    return out
