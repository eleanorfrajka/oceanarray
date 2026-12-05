"""Colorbars: discrete bounds and round ticks for a range, and a colorbar with its unit above."""

from __future__ import annotations

import math
from typing import Any

import matplotlib
import matplotlib.colors as mcolors
import matplotlib.contour as mcontour
import matplotlib.ticker as mticker
import numpy as np

from oceanarray.plotters.ticks import NICE_STEPS
from oceanarray.reports._vendored import design_tokens as report_tokens

#: Percentiles of the data giving a colorbar's limits when none are given.
COLORBAR_PERCENTILES: tuple[float, float] = (5, 95)


def clear_bad_cmap(name: str) -> mcolors.Colormap:
    """Return the named colormap with masked (empty) values drawn clear.

    A transparent "bad" colour lets whatever is behind (e.g. σθ contours) show
    through empty cells.

    Parameters
    ----------
    name : str
        A registered colormap name, e.g. ``"YlOrRd"``.

    Returns
    -------
    matplotlib.colors.Colormap
    """
    return matplotlib.colormaps[name].with_extremes(bad="none")


def unit_colorbar(
    cax: Any,
    mappable: Any,
    *,
    unit: str = "",
    ticks: np.ndarray | None = None,
    ticklabels: list[str] | None = None,
    extend: str | None = None,
) -> Any:
    """Draw *mappable*'s colorbar in *cax* with the unit as a title above the bar.

    End triangles mark the ends where the mapped values pass the color limits.

    Parameters
    ----------
    cax : matplotlib.axes.Axes
        Pre-placed colorbar axes (from :func:`square_axes_grid`).
    mappable : matplotlib.cm.ScalarMappable
        The artist to map.
    unit : str, optional
        Unit above the bar; empty for none.
    ticks : numpy.ndarray, optional
        Tick positions.
    ticklabels : list of str, optional
        Tick labels, one per tick.
    extend : {"neither", "min", "max", "both"}, optional
        Colorbar ends; default from the mapped values (:func:`colorbar_extend`).

    Returns
    -------
    matplotlib.colorbar.Colorbar
        The colorbar.
    """
    if extend is None and not isinstance(mappable, mcontour.ContourSet):
        norm = mappable.norm
        extend = colorbar_extend(mappable.get_array(), norm.vmin, norm.vmax)
    kwargs = {} if extend is None else {"extend": extend}
    cb = cax.figure.colorbar(mappable, cax=cax, ticks=ticks, **kwargs)
    if ticklabels is not None:
        if ticks is None or len(ticklabels) != len(ticks):
            raise ValueError("ticklabels must match ticks in length")
        # Pin the locator to the given ticks so the labels can't drift onto
        # auto-placed positions (FixedLocator/FixedFormatter must agree).
        cax.yaxis.set_major_locator(mticker.FixedLocator(list(ticks)))
        cax.set_yticklabels(ticklabels)
    if unit:
        cax.set_title(unit, fontsize=report_tokens.ANNOT_FS)
    return cb


def colorbar_extend(values: Any, vmin: float | None, vmax: float | None) -> str:
    """Return the colorbar ends to mark: where finite *values* pass the limits.

    Parameters
    ----------
    values : array_like or None
        The mapped values; NaN and masked values are ignored.
    vmin, vmax : float or None
        The color limits.

    Returns
    -------
    str
        ``"neither"``, ``"min"``, ``"max"`` or ``"both"``.
    """
    data = np.ma.masked_invalid(np.ma.asarray(values, dtype=float)).compressed()
    if data.size == 0 or vmin is None or vmax is None:
        return "neither"
    low = bool((data < vmin).any())
    high = bool((data > vmax).any())
    return {(False, False): "neither", (True, False): "min", (False, True): "max"}.get(
        (low, high), "both"
    )


def nice_colorbar_bounds(vmin: float, vmax: float, n: int = 20) -> np.ndarray:
    """Return the boundaries of a discrete colorbar with about *n* levels (for ``BoundaryNorm``).

    Parameters
    ----------
    vmin, vmax : float
        Data range to cover.
    n : int, optional
        Target number of levels.

    Returns
    -------
    numpy.ndarray
        Even steps from at or below *vmin* to at or above *vmax*; ``vmin ± 1`` for an
        empty range.

    Examples
    --------
    >>> nice_colorbar_bounds(0.87, 7.23)[[0, 1, -1]]
    array([0.75, 1.  , 7.25])
    """
    # Snap the step to NICE_STEPS (as the tick locator does) and align bounds to
    # integer multiples of it spanning [vmin, vmax], so round tick labels (0.2, 100)
    # land on color-step boundaries rather than between them (as a 0.03 or 30 step
    # would). E.g. T 0.87-7.23 -> step 0.25, bounds 0.75-7.25; S 34.782-35.139 ->
    # step 0.02, bounds 34.78-35.14.
    span = vmax - vmin
    if span <= 0:
        return np.linspace(vmin - 1, vmin + 1, n + 1)
    raw_step = span / n
    mag = 10.0 ** math.floor(math.log10(raw_step))
    frac = raw_step / mag  # in [1, 10)
    nice_frac = min(NICE_STEPS, key=lambda c: abs(c - frac))
    nice_step = nice_frac * mag
    lo = math.floor(vmin / nice_step) * nice_step
    hi = math.ceil(vmax / nice_step) * nice_step
    n_steps = int(round((hi - lo) / nice_step))
    return lo + nice_step * np.arange(n_steps + 1)


def colorbar_norm(
    values: np.ndarray | None = None,
    *,
    vmin: float | None = None,
    vmax: float | None = None,
    n: int = 20,
    symmetric: bool = False,
    percentiles: tuple[float, float] = COLORBAR_PERCENTILES,
) -> tuple[np.ndarray, mcolors.BoundaryNorm]:
    """Return ``(bounds, norm)`` for a discrete colorbar, from *vmin*/*vmax* or percentiles of *values*.

    Parameters
    ----------
    values : numpy.ndarray, optional
        Values for the percentile limits not given.
    vmin, vmax : float, optional
        Explicit limits.
    n : int, optional
        Target number of levels.
    symmetric : bool, optional
        Make the range symmetric about zero.
    percentiles : tuple of float, optional
        Percentiles of *values* for the limits not given.

    Returns
    -------
    bounds : numpy.ndarray
    norm : matplotlib.colors.BoundaryNorm

    Raises
    ------
    ValueError
        Neither *values* nor both limits given.
    """
    if vmin is None or vmax is None:
        if values is None:
            raise ValueError("Provide either values or both vmin and vmax.")
        finite = values[np.isfinite(values)]
        if finite.size == 0:
            vmin = vmin if vmin is not None else 0.0
            vmax = vmax if vmax is not None else 1.0
        else:
            if vmin is None:
                vmin = float(np.nanpercentile(finite, percentiles[0]))
            if vmax is None:
                vmax = float(np.nanpercentile(finite, percentiles[1]))
    if symmetric:
        abs_max = max(abs(float(vmin)), abs(float(vmax)), 1e-9)
        vmin, vmax = -abs_max, abs_max
    bounds = nice_colorbar_bounds(float(vmin), float(vmax), n=n)
    norm = mcolors.BoundaryNorm(bounds, ncolors=256)
    return bounds, norm


def cut_norm(bounds: np.ndarray, values: Any) -> tuple[mcolors.BoundaryNorm, str]:
    """Return ``(norm, extend)`` for *bounds*, the norm carrying the ends *values* pass.

    The one place that pairs a :class:`~matplotlib.colors.BoundaryNorm` with the
    :func:`colorbar_extend` of its mapped values, so a mesh clips exactly where its
    colorbar shows an arrow.

    Parameters
    ----------
    bounds : numpy.ndarray
        Discrete colour boundaries (from :func:`nice_colorbar_bounds`).
    values : array_like
        The mapped values; set which ends get an arrow.

    Returns
    -------
    norm : matplotlib.colors.BoundaryNorm
        With ``extend`` baked in.
    extend : str
        ``"neither"``, ``"min"``, ``"max"`` or ``"both"``.
    """
    extend = colorbar_extend(values, float(bounds[0]), float(bounds[-1]))
    return mcolors.BoundaryNorm(bounds, ncolors=256, extend=extend), extend
