"""T-S panels and elements: dots, counts, profiles and medians on salinity × temperature axes.

A ``plot_ts_*`` function fills one panel and returns its colorbar's mappable or
None; a ``draw_ts_*`` function adds one element and returns what it added.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import TYPE_CHECKING, Any

import numpy as np
from matplotlib import colors as mcolors
from numpy.lib.stride_tricks import sliding_window_view

from oceanarray.plotters.colorbars import (
    clear_bad_cmap,
    colorbar_norm,
    unit_colorbar,
)
from oceanarray.plotters.ticks import nice_ticks
from oceanarray.reports._vendored import design_tokens as report_tokens

if TYPE_CHECKING:
    import matplotlib.pyplot as plt

#: A contour label centered closer than this share of the axis range to a frame
#: edge is removed (it would be cut).
SIGMA_LABEL_EDGE: float = 0.01
#: Contour labels placed along each contour, at even steps of its in-frame part; a
#: contour shorter in the frame than SIGMA_LABEL_SPACING (axis fractions) gets one.
SIGMA_LABELS_PER_CONTOUR: int = 2
SIGMA_LABEL_SPACING: float = 0.6

#: Round contour intervals for σ on a T-S diagram (kg m⁻³).
_SIGMA_INTERVALS: tuple[float, ...] = (0.05, 0.1, 0.2, 0.25, 0.5, 1.0, 2.0)

#: The title above a heat map's colorbar.
_COUNT_LABEL = r"$\log_{10}$(count)"


def sigma_contour_levels(lo: float, hi: float) -> tuple[float, np.ndarray]:
    """Return a round contour interval and its levels between *lo* and *hi*.

    Parameters
    ----------
    lo, hi : float
        σ range (kg m⁻³).

    Returns
    -------
    tuple of (float, numpy.ndarray)
        The smallest round interval giving at most ten levels, and the levels.
    """
    span = max(hi - lo, 1e-6)
    interval = next(
        (d for d in _SIGMA_INTERVALS if span / d <= 10), _SIGMA_INTERVALS[-1]
    )
    first = np.ceil(lo / interval - 1e-9) * interval
    levels = np.arange(first, hi + 1e-9, interval)
    return interval, np.round(levels, 6)


def _values(v: Any, data: Any) -> np.ndarray:
    """Return *v* as an array, read from *data* when it is a name."""
    return np.asarray(data[v] if isinstance(v, str) else v)


def _finish(
    ax: plt.Axes,
    xlabel: str | None,
    ylabel: str | None,
    cax: plt.Axes | None = None,
    mappable: Any = None,
    cbar_label: str | None = None,
) -> None:
    """Set the axis titles given and draw *mappable*'s colorbar in *cax*, titled *cbar_label*."""
    if xlabel is not None:
        ax.set_xlabel(xlabel)
    if ylabel is not None:
        ax.set_ylabel(ylabel)
    if cax is not None and mappable is not None:
        ticks = nice_ticks(mappable.norm.vmin, mappable.norm.vmax)
        unit_colorbar(cax, mappable, unit=cbar_label or "", ticks=ticks)


def plot_ts_scatter(
    ax: plt.Axes,
    x: Any,
    y: Any,
    *,
    c: Any = None,
    color: Any = None,
    colors: Sequence[Any] | None = None,
    data: Any = None,
    cax: plt.Axes | None = None,
    cmap: Any = None,
    norm: mcolors.Normalize | None = None,
    s: float = 4,
    alpha: float = 0.6,
    marker: str | None = None,
    zorder: float | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
    cbar_label: str | None = None,
) -> Any:
    """Draw T-S dots in one color, a color each, or colored by values.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes.
    x, y : array-like or str
        Salinity and temperature, or names in *data*.
    c : array-like or str, optional
        Values mapped through *cmap*, or their name in *data*.
    color : color, optional
        One color for every dot.
    colors : sequence of color, optional
        A color per dot.
    data : xarray.Dataset or mapping, optional
        Where names are read.
    cax : matplotlib.axes.Axes, optional
        Colorbar axes.
    cmap, norm : optional
        Colormap and norm of *c*.
    s : float, optional
        Dot area (points²).
    alpha : float, optional
        Opacity.
    marker : str, optional
        Marker.
    zorder : float, optional
        Drawing order; default matplotlib's.
    xlabel, ylabel : str, optional
        Axis titles; None sets none.
    cbar_label : str, optional
        Title above the colorbar.

    Returns
    -------
    matplotlib.collections.PathCollection or None
        The dots when colored by *c*; None without a finite point.
    """
    xv, yv = _values(x, data), _values(y, data)
    values = None if c is None else _values(c, data)
    if not (np.isfinite(xv) & np.isfinite(yv)).any():
        _finish(ax, xlabel, ylabel)
        return None
    given = {"color": color, "zorder": zorder}
    dots = ax.scatter(
        xv,
        yv,
        c=values if values is not None else colors,
        cmap=cmap,
        norm=norm,
        s=s,
        linewidths=0,
        alpha=alpha,
        marker=marker,
        rasterized=True,
        **{k: v for k, v in given.items() if v is not None},
    )
    mappable = dots if values is not None else None
    _finish(ax, xlabel, ylabel, cax, mappable, cbar_label)
    return mappable


def plot_ts_heatmap(
    ax: plt.Axes,
    x: Any,
    y: Any,
    *,
    data: Any = None,
    bins: int | tuple[int, int] = 80,
    cax: plt.Axes | None = None,
    cmap: str = "YlOrRd",
    xlabel: str | None = None,
    ylabel: str | None = None,
    cbar_label: str | None = _COUNT_LABEL,
) -> Any:
    """Draw log₁₀ of the T-S points per bin over the axes limits, empty bins clear.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes, limits set.
    x, y : array-like or str
        Salinity and temperature, or names in *data*.
    data : xarray.Dataset or mapping, optional
        Where names are read.
    bins : int or tuple of int, optional
        Bins per axis, or along salinity and temperature (as ``numpy.histogram2d``).
    cax : matplotlib.axes.Axes, optional
        Colorbar axes.
    cmap : str, optional
        Colormap.
    xlabel, ylabel : str, optional
        Axis titles; None sets none.
    cbar_label : str, optional
        Title above the colorbar.

    Returns
    -------
    matplotlib.collections.QuadMesh or None
        The counts; None without a point inside the limits.
    """
    nx, ny = np.broadcast_to(bins, 2)
    x_edges = np.linspace(*ax.get_xlim(), nx + 1)
    y_edges = np.linspace(*ax.get_ylim(), ny + 1)
    counts = np.histogram2d(
        _values(x, data).ravel(), _values(y, data).ravel(), bins=[x_edges, y_edges]
    )[0].T
    if not counts.any():
        _finish(ax, xlabel, ylabel)
        return None
    log_counts = np.ma.masked_where(counts == 0, np.log10(counts + 1))
    lo, hi = float(log_counts.min()), float(log_counts.max())
    _bounds, norm = colorbar_norm(vmin=lo, vmax=hi)
    mesh = ax.pcolormesh(
        x_edges,
        y_edges,
        log_counts,
        # Empty bins clear, so the contours behind show through them.
        cmap=clear_bad_cmap(cmap),
        norm=norm,
        shading="flat",
    )
    _finish(ax, xlabel, ylabel, cax, mesh, cbar_label)
    return mesh


def plot_ts_profiles(
    ax: plt.Axes,
    x: Any,
    y: Any,
    *,
    data: Any = None,
    colors: Sequence[Any] | None = None,
    linestyles: Sequence[Any] | None = None,
    legend_labels: Sequence[str] | None = None,
    linewidth: float | None = None,
    alpha: float | None = None,
    zorder: float | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
) -> None:
    """Draw a T-S line per profile through its finite levels.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes.
    x, y : array-like or str
        Salinity and temperature, ``(profile, level)``, or names in *data*.
    data : xarray.Dataset or mapping, optional
        Where names are read.
    colors, linestyles, legend_labels : sequence, optional
        Color, line style and legend entry per profile.
    linewidth, alpha : float, optional
        Line width (points) and opacity; default matplotlib's.
    zorder : float, optional
        Drawing order; default matplotlib's.
    xlabel, ylabel : str, optional
        Axis titles; None sets none.

    Returns
    -------
    None
        Draws on *ax*.
    """
    xv = np.atleast_2d(_values(x, data))
    yv = np.atleast_2d(_values(y, data))
    ok = np.isfinite(xv) & np.isfinite(yv)
    given = {
        "linewidth": linewidth,
        "alpha": alpha,
        "zorder": zorder,
    }
    style = {k: v for k, v in given.items() if v is not None}
    for k in np.flatnonzero(ok.any(axis=1)):
        own = {
            key: v[k]
            for key, v in (
                ("color", colors),
                ("ls", linestyles),
                ("label", legend_labels),
            )
            if v is not None
        }
        ax.plot(
            np.where(ok[k], xv[k], np.nan),
            np.where(ok[k], yv[k], np.nan),
            **own,
            **style,
        )
    _finish(ax, xlabel, ylabel)


def plot_ts_medians(
    ax: plt.Axes,
    x: Any,
    y: Any,
    *,
    xerr: Any = None,
    yerr: Any = None,
    data: Any = None,
    color: Any = None,
    marker: str = "o",
    markersize: float = 5.0,
    zorder: float | None = None,
    xlabel: str | None = None,
    ylabel: str | None = None,
) -> None:
    """Draw T-S medians, with whiskers when given their lengths.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes.
    x, y : array-like or str
        Medians of salinity and temperature, or names in *data*.
    xerr, yerr : array-like, optional
        Whisker lengths below and above each median, shape ``(2, n)``, as in
        ``Axes.errorbar``.
    data : xarray.Dataset or mapping, optional
        Where names are read.
    color : color, optional
        Marker and whisker color.
    marker : str, optional
        Marker.
    markersize : float, optional
        Marker size (points).
    zorder : float, optional
        Drawing order.
    xlabel, ylabel : str, optional
        Axis titles; None sets none.

    Returns
    -------
    None
        Draws on *ax*.
    """
    xv, yv = _values(x, data), _values(y, data)
    edge = {"markeredgecolor": "black", "markeredgewidth": 0.4}
    if zorder is not None:
        edge["zorder"] = zorder
    if xerr is None and yerr is None:
        ax.plot(xv, yv, ls="none", marker=marker, color=color, ms=markersize, **edge)
    else:
        ax.errorbar(
            xv,
            yv,
            xerr=xerr,
            yerr=yerr,
            fmt=marker,
            color=color,
            ecolor=color,
            elinewidth=1.0,
            markersize=markersize,
            **edge,
        )
    _finish(ax, xlabel, ylabel)


def draw_ts_outlines(
    ax: plt.Axes,
    xs: Sequence[np.ndarray],
    ys: Sequence[np.ndarray],
    *,
    colors: Sequence[Any],
    linestyles: Sequence[Any],
    fraction: float,
    bins: tuple[int, int],
) -> list:
    """Outline the densest region holding *fraction* of each set of T-S points.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes, limits set.
    xs, ys : sequence of numpy.ndarray
        Salinity and temperature per set.
    colors, linestyles : sequence
        Color and line style per set.
    fraction : float
        Share of points inside each outline.
    bins : tuple of int
        Bins along salinity and temperature (counts smoothed over 3 × 3).

    Returns
    -------
    list of matplotlib.contour.QuadContourSet
        One per set with points in view.
    """
    x_edges = np.linspace(*ax.get_xlim(), bins[0] + 1)
    y_edges = np.linspace(*ax.get_ylim(), bins[1] + 1)
    x_mid, y_mid = (x_edges[:-1] + x_edges[1:]) / 2, (y_edges[:-1] + y_edges[1:]) / 2
    drawn = []
    for x, y, color, ls in zip(xs, ys, colors, linestyles, strict=True):
        counts = np.histogram2d(x, y, bins=[x_edges, y_edges])[0]
        # Each bin averaged over its 3 × 3 neighborhood.
        H = sliding_window_view(np.pad(counts, 1), (3, 3)).mean(axis=(-1, -2))
        if H.sum() > 0:
            # The outline is the value whose higher bins hold *fraction* of the counts.
            flat = np.sort(H.ravel())[::-1]
            at = np.searchsorted(np.cumsum(flat) / flat.sum(), fraction)
            drawn.append(
                ax.contour(
                    x_mid,
                    y_mid,
                    H.T,
                    levels=[float(flat[min(at, flat.size - 1)])],
                    colors=[color],
                    linestyles=[ls],
                    linewidths=0.9,
                    zorder=3,
                )
            )
    return drawn


def draw_ts_flags(
    ax: plt.Axes,
    x: Any,
    y: Any,
    *,
    flags: Any,
    markers: dict[int, tuple[str, dict]],
) -> dict[int, int]:
    """Mark the values whose flag has a marker, with a legend when any is marked.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes.
    x, y : array-like
        Salinity and temperature.
    flags : array-like
        One flag per value.
    markers : dict
        Flag -> (legend label, ``Axes.scatter`` style).

    Returns
    -------
    dict of int to int
        Values marked per flag.
    """
    xv, yv, fv = np.asarray(x), np.asarray(y), np.asarray(flags)
    counts = {}
    for flag, (label, style) in markers.items():
        pick = fv == flag
        counts[flag] = int(pick.sum())
        if counts[flag]:
            ax.scatter(xv[pick], yv[pick], label=label, **style)
    if any(counts.values()):
        ax.legend(loc="best", framealpha=0.8)
    return counts


def _interval_format(interval: float) -> str:
    """Return the ``%`` format that prints each multiple of *interval* with its digits."""
    digits = max(0, -int(np.floor(np.log10(interval) + 1e-9)))
    if abs(interval * 10**digits - round(interval * 10**digits)) > 1e-6:
        digits += 1
    return f"%.{digits}f"


def _label_along(
    ax: plt.Axes, cs: Any, extent: np.ndarray, fmt: str, fontsize: Any
) -> None:
    """Label each contour of *cs* at even steps along its part inside *extent*."""
    (x_lo, x_hi), (y_lo, y_hi) = extent
    dx, dy = SIGMA_LABEL_EDGE * (x_hi - x_lo), SIGMA_LABEL_EDGE * (y_hi - y_lo)

    def inside(x: np.ndarray, y: np.ndarray) -> np.ndarray:
        return (x_lo + dx <= x) & (x <= x_hi - dx) & (y_lo + dy <= y) & (y <= y_hi - dy)

    at = []
    for segments in cs.allsegs:
        line = [seg[inside(seg[:, 0], seg[:, 1])] for seg in segments if len(seg)]
        line = np.concatenate(line) if line else np.empty((0, 2))
        if len(line) < 2:
            continue
        # Distance along the contour, in axis fractions; a short one gets one label.
        step = np.hypot(
            np.diff(line[:, 0]) / (x_hi - x_lo), np.diff(line[:, 1]) / (y_hi - y_lo)
        )
        along = np.concatenate([[0.0], np.cumsum(step)])
        n = SIGMA_LABELS_PER_CONTOUR if along[-1] >= SIGMA_LABEL_SPACING else 1
        for frac in np.arange(1, n + 1) / (n + 1):
            at.append(tuple(line[np.searchsorted(along, frac * along[-1])]))
    placed = ax.clabel(cs, fmt=fmt, fontsize=fontsize, inline=True, manual=at or False)
    for label in placed:
        if not inside(*(np.array(v) for v in label.get_position())):
            label.remove()


def draw_ts_contours(
    ax: plt.Axes,
    f: Callable[[tuple[float, float], tuple[float, float]], tuple],
    *,
    levels: Sequence[float] | None = None,
    fmt: str | None = None,
    color: Any = "0.35",
    linestyle: Any = "solid",
    linewidth: float = 0.6,
    fontsize: Any = None,
    zorder: float = 0,
) -> float | None:
    """Draw one labeled contour set (σ0, σ2, …) over the axes limits, once they are set.

    Parameters
    ----------
    ax : matplotlib.axes.Axes
        T-S axes, limits set.
    f : callable
        ``f(xlim, ylim) -> (x, y, value)`` on a grid.
    levels : sequence of float, optional
        Contour values; default a round interval.
    fmt : str, optional
        Label format, as in ``Axes.clabel``, with the labels placed by matplotlib;
        default each level's digits, at even steps along each contour.
    color, linestyle : optional
        Line color and style.
    linewidth : float, optional
        Line width (points).
    fontsize : optional
        Label size.
    zorder : float, optional
        Drawing order; the default puts the lines behind the data.

    Returns
    -------
    float or None
        The interval chosen when *levels* is not given.
    """
    x, y, value = f(ax.get_xlim(), ax.get_ylim())
    if not np.isfinite(value).any():
        return None
    interval = None
    if levels is None:
        interval, levels = sigma_contour_levels(
            float(np.nanmin(value)), float(np.nanmax(value))
        )
    cs = ax.contour(
        x,
        y,
        value,
        levels=levels,
        colors=color,
        linewidths=linewidth,
        linestyles=linestyle,
        zorder=zorder,
    )
    fontsize = report_tokens.CLABEL_FS if fontsize is None else fontsize
    if fmt is not None:
        ax.clabel(cs, fontsize=fontsize, fmt=fmt)
        return interval
    extent = np.array([[np.min(x), np.max(x)], [np.min(y), np.max(y)]], dtype=float)
    _label_along(
        ax,
        cs,
        extent,
        "%g" if interval is None else _interval_format(interval),
        fontsize,
    )
    return interval
