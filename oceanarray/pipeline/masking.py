"""``mask_flags``: which flagged values are hidden from the pages and the grid.

A value is left out when **either** its flag or the originator's mapped flag is in the mask
flags; the stack records them as ``stack_mask_flags`` and the grid may only add flags
(:mod:`oceanarray.mask_flags`).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

import numpy as np
import xarray as xr

from oceanarray import _deprecated, mask_flags
from oceanarray.mask_flags import (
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
        From :mod:`oceanarray.mask_flags`.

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


def _stack_rule(
    mooring: Mapping[str, object] | None,
    given: Iterable[int] | Mapping[str, Iterable[int]] | None = None,
) -> mask_flags.MaskFlags:
    """Adapt the 0.6.2 ``stack_rule(mooring, given=)`` to :func:`~oceanarray.mask_flags.resolve_stack_mask_flags`."""
    return mask_flags.resolve_stack_mask_flags(mooring, given)


def _combine(
    stack_rule: Mapping[str, tuple[int, ...]],
    grid_rule: Mapping[str, tuple[int, ...]] | None,
) -> mask_flags.MaskFlags:
    """Adapt the 0.6.2 ``combine`` to :func:`~oceanarray.mask_flags.resolve_grid_mask_flags`."""
    return mask_flags.resolve_grid_mask_flags(stack_rule, grid_rule)


def _union(
    stack_rule: Mapping[str, tuple[int, ...]],
    extra: Mapping[str, tuple[int, ...]],
) -> mask_flags.MaskFlags:
    """Adapt the 0.6.2 ``union`` to :func:`~oceanarray.mask_flags.add_mask_flags`."""
    return mask_flags.add_mask_flags(stack_rule, extra)


def _rule_words(rule: Mapping[str, tuple[int, ...]], *, table: bool = False) -> str:
    """Adapt the 0.6.2 ``rule_words(rule, table=)`` to :func:`~oceanarray.mask_flags.mask_flags_text`."""
    return mask_flags.mask_flags_text(rule, table=table)


#: Released 0.6.2 names that moved to :mod:`oceanarray.mask_flags`; each warns until 0.8.0.
__getattr__ = _deprecated.moved_names(
    __name__,
    {
        "Rule": lambda: mask_flags.MaskFlags,
        "STACK_ATTR": lambda: mask_flags.STACK_ATTR,
        "FLAGGED_VARIABLES": lambda: mask_flags.FLAGGED_VARIABLES,
        "FLAG_SOURCES": lambda: mask_flags.FLAG_SOURCES,
        "resolve_mask_flags": lambda: mask_flags.resolve_mask_flags,
        "to_json": lambda: mask_flags.to_json,
        "stack_rule": lambda: _stack_rule,
        "combine": lambda: _combine,
        "union": lambda: _union,
        "rule_words": lambda: _rule_words,
    },
)
