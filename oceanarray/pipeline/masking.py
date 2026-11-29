"""``mask_flags``: which flagged values are hidden from the pages and the grid.

A value is left out when **either** its flag or the originator's mapped flag is in the rule;
the stack records it as ``stack_mask_flags`` and the grid may only add flags (:mod:`oceanarray.mask_rules`).
"""

from __future__ import annotations

from collections.abc import Mapping

import numpy as np
import xarray as xr

from oceanarray.mask_rules import (
    ADCP_VELOCITY_QC,
    VELOCITY_GROUP,
    flags_for,
    from_attrs,
)
from oceanarray.originator_flags import MAPPED_SUFFIX


def _flag_values(ds: xr.Dataset, name: str, like: xr.DataArray) -> np.ndarray | None:
    """Return flag variable *name* laid out like *like*, or None when absent."""
    if name not in ds.data_vars or set(ds[name].dims) != set(like.dims):
        return None
    return ds[name].transpose(*like.dims).values


def flagged(
    ds: xr.Dataset, var: str, rule: Mapping[str, tuple[int, ...]]
) -> np.ndarray:
    """Return where *rule* hides values of *var* (velocity also by ``velocity_flag`` and the ADCP flags).

    Parameters
    ----------
    ds : xarray.Dataset
        A stack, Stack cat or instrument file.
    var : str
        The data variable.
    rule : Mapping
        From :mod:`oceanarray.mask_rules`.

    Returns
    -------
    numpy.ndarray of bool
        The shape of ``ds[var]``.
    """
    like = ds[var]
    hide = flags_for(rule, var)
    out = np.zeros(like.shape, dtype=bool)
    names = [f"{var}_qc", f"{var}{MAPPED_SUFFIX}"]
    if var in VELOCITY_GROUP:
        names += ["velocity_flag", *ADCP_VELOCITY_QC]
        names += [f"{v}{MAPPED_SUFFIX}" for v in sorted(VELOCITY_GROUP)]
    for name in names:
        values = _flag_values(ds, name, like)
        if values is not None:
            out |= np.isin(values, hide)
    return out


def masked(
    ds: xr.Dataset, var: str, rule: Mapping[str, tuple[int, ...]] | None = None
) -> np.ndarray:
    """Return the values of *var* as float, NaN where *rule* hides them.

    Parameters
    ----------
    ds : xarray.Dataset
        A stack, Stack cat or instrument file.
    var : str
        The data variable.
    rule : Mapping, optional
        Default ``stack_mask_flags``, else ``MASK_FLAGS``.

    Returns
    -------
    numpy.ndarray
        A float copy of ``ds[var].values``.
    """
    rule = from_attrs(ds.attrs) if rule is None else rule
    values = ds[var].values.astype(np.float64)
    values[flagged(ds, var, rule)] = np.nan
    return values
