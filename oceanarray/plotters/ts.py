"""T-S diagram figures: each picks the data (masking, θ) and draws it from :mod:`.ts_panels`."""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from oceanarray import _deprecated
from oceanarray.pipeline.masking import masked
from oceanarray.reports._vendored import design_tokens as report_tokens

from ..config import labels
from . import ts_panels
from .colorbars import (
    clear_bad_cmap,
    colorbar_norm,
    nice_colorbar_ticks,
    unit_colorbar,
)
from .helpers import FLAG_SOURCES, as_dataset
from .helpers import QC_MARKER as _QC_MARKER
from .primitives import plot_title, square_axes_grid
from .ts_panels import (
    draw_ts_contours,
    draw_ts_flags,
    draw_ts_outlines,
    plot_ts_heatmap,
    plot_ts_medians,
    plot_ts_profiles,
    plot_ts_scatter,
)

if TYPE_CHECKING:
    import matplotlib.pyplot as plt
    import xarray as xr

    from oceanarray.analysis.derived import DerivedFields

logger = logging.getLogger(__name__)

#: x-axis label of every T-S panel: ``"Salinity (PSU)"`` (practical salinity, PSS-78).
SALINITY_LABEL: str = labels.registry_label("salinity")

#: Legend label and marker of the suspect (3) and bad (4) values on the instrument page.
_FLAG_MARKERS: dict[int, tuple[str, dict]] = {
    3: ("suspect", _QC_MARKER[3]),
    4: ("bad", _QC_MARKER[4]),
}


def _theta(
    ds: xr.Dataset,
    temperature: np.ndarray,
    salinity: np.ndarray,
    pressure: np.ndarray | None,
    derived: DerivedFields | None = None,
) -> tuple[np.ndarray, Callable | None, str]:
    """Return θ where the position is known (else in-situ T), σθ on a grid there (else None), and the y label."""
    from oceanarray.analysis.derived import (
        mooring_position,
        potential_density_grid,
        potential_temperature_of,
    )

    if derived is not None:
        lat, lon = derived.latitude, derived.longitude
    else:
        lat, lon = mooring_position(ds)
    known = lat is not None and lon is not None
    sigma0 = (
        functools.partial(potential_density_grid, latitude=lat, longitude=lon)
        if known
        else None
    )
    theta = None if derived is None else derived.theta
    if theta is not None and np.shape(theta) == np.shape(temperature):
        values = np.where(np.isfinite(temperature), np.asarray(theta, float), np.nan)
        return values, sigma0, labels.label_text(ds, "potential_temperature")
    if pressure is not None and known:
        values = potential_temperature_of(temperature, salinity, pressure, lat, lon)
        return values, sigma0, labels.label_text(ds, "potential_temperature")
    return temperature, None, labels.label_text(ds, "temperature")


#: The on-figure note and the caption words for a T-S figure without σθ.
NO_SIGMA_NOTE: str = "σθ not drawn: {reason}"


def no_sigma_reason(ds: xr.Dataset, derived: DerivedFields | None = None) -> str:
    """Return why a T-S figure of *ds* has no σθ: ``"no mooring position"`` or ``"no pressure"``.

    Parameters
    ----------
    ds : xarray.Dataset
        The product the figure is drawn from.
    derived : DerivedFields or None, optional
        The page's derived quantities (its position is used when given).

    Returns
    -------
    str
    """
    from oceanarray.analysis.derived import mooring_position

    if derived is not None:
        lat, lon = derived.latitude, derived.longitude
    else:
        lat, lon = mooring_position(ds, warn=False)
    return "no mooring position" if lat is None or lon is None else "no pressure"


def _note_no_sigma(ax: plt.Axes, ds: xr.Dataset, derived: DerivedFields | None) -> None:
    """Write on *ax* why σθ is not drawn, and log it; None, as no contour interval."""
    reason = no_sigma_reason(ds, derived)
    logger.warning(
        "%s: σθ contours not drawn on the T-S figure: %s",
        ds.attrs.get("mooring_name", "product"),
        reason,
    )
    ax.text(
        0.02,
        0.98,
        NO_SIGMA_NOTE.format(reason=reason),
        transform=ax.transAxes,
        ha="left",
        va="top",
        fontsize=report_tokens.ANNOT_FS,
        color="0.35",
        zorder=5,
    )


#: Height (inches) of one row of a deployment legend below a T-S panel.
_LEGEND_ROW_IN: float = 0.22
#: Right margin (inches) of T-S panels without a colorbar: half the last tick label.
_RIGHT_IN: float = 0.25


def ts_axes(
    width_in: float,
    ncols: int = 1,
    *,
    colorbar: bool = True,
    cbar_txt_in: float | None = None,
    legend_rows: int = 0,
) -> tuple[plt.Figure, np.ndarray, np.ndarray | None]:
    """Lay out a row of square T-S panels, top and right axes off.

    Parameters
    ----------
    width_in : float
        Figure width (inches).
    ncols : int, optional
        Panels side by side.
    colorbar : bool, optional
        A colorbar strip right of each panel, reserved so the panels keep their size.
    cbar_txt_in : float, optional
        Width (inches) of each strip's labels.
    legend_rows : int, optional
        Rows of a legend below the panels, room reserved.

    Returns
    -------
    tuple of (matplotlib.figure.Figure, numpy.ndarray, numpy.ndarray or None)
        The figure, the axes and the colorbar axes (None without *colorbar*).
    """
    fig, axes, caxes = square_axes_grid(
        width_in,
        1,
        ncols,
        colorbar=colorbar,
        per_panel_colorbar=colorbar,
        cbar_txt_in=cbar_txt_in,
        bottom_pad_in=legend_rows * _LEGEND_ROW_IN,
        right_in=_RIGHT_IN,
    )
    for ax in axes[0]:
        ax.spines[["top", "right"]].set_visible(False)
    return fig, axes[0], None if caxes is None else caxes[0]


def _set_limits(
    axes: Iterable[plt.Axes], s_lim: tuple[float, float], t_lim: tuple[float, float]
) -> None:
    """Set the salinity and temperature limits of every axes in *axes*."""
    for ax in axes:
        ax.set_xlim(*s_lim)
        ax.set_ylim(*t_lim)


def _worse_flags(ds: xr.Dataset, n: int, sources: tuple[str, ...]) -> np.ndarray:
    """Return the worse of temperature's and salinity's flags 3 and 4 (else 1), each the worse of the sets read."""
    from .helpers import marker_flags

    combined = np.ones(n, dtype=np.int8)
    for var in ("temperature", "salinity"):
        flags = marker_flags(ds, var, sources)
        if flags is not None:
            flags = flags.ravel()
            for f in (3, 4):
                combined[flags == f] = np.maximum(combined[flags == f], f)
    return combined


def _nice_axis_limits(
    x: np.ndarray, *, plow: float = 1.0, phigh: float = 99.0, pad_frac: float = 0.05
) -> tuple[float, float]:
    """Return padded, outward-rounded axis limits from robust percentiles."""
    # Percentiles (default 1st/99th) keep outliers from stretching the axis; pad each
    # side by pad_frac of that range, then round outward to a tenth of the range's
    # order of magnitude so ticks land on round values.
    p_lo = float(np.nanpercentile(x, plow))
    p_hi = float(np.nanpercentile(x, phigh))
    rng = p_hi - p_lo
    if not np.isfinite(rng) or rng <= 0:
        return p_lo - 0.5, p_hi + 0.5
    lo = p_lo - pad_frac * rng
    hi = p_hi + pad_frac * rng
    step = 10.0 ** np.floor(np.log10(rng)) / 10.0
    return float(np.floor(lo / step) * step), float(np.ceil(hi / step) * step)


def _masked_ts(ds: xr.Dataset, derived: DerivedFields | None) -> tuple:
    """Return flat S, θ (else T), masked pressure or None, the values masking keeps, σθ on a grid and the y label."""
    has_p = "pressure" in ds.data_vars
    S = ds["salinity"].values.astype(float)
    T, sigma0, t_label = _theta(
        ds,
        ds["temperature"].values.astype(float),
        S,
        ds["pressure"].values.astype(float) if has_p else None,
        derived,
    )
    S, T = S.ravel(), T.ravel()
    # Pressure: nominal and interpolated values (7, 8) are kept.
    P = masked(ds, "pressure").ravel() if has_p else None
    shown = np.isfinite(S) & np.isfinite(T)
    for var in ("temperature", "salinity"):
        shown &= np.isfinite(masked(ds, var).ravel())
    if P is not None:
        shown &= np.isfinite(P)
    return S, T, P, shown, sigma0, t_label


def fig_ts_diagram(
    ds: xr.Dataset,
    *,
    width_in: float = report_tokens.W_FULL,
    derived: DerivedFields | None = None,
    flag_sources: tuple[str, ...] | None = None,
    full_range: bool = False,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S of an instrument file or a stack, masked: by pressure, as counts and by O₂ saturation.

    Parameters
    ----------
    ds : xarray.Dataset
        An instrument's stage file or a stack.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    flag_sources : tuple of str or None, optional
        Flag-variable suffixes whose suspect and bad values are marked; None marks none.
    full_range : bool, optional
        Axes over every value, not the 1–99 % range; with *flag_sources*, the flagged ones too.
    record : dict or None, optional
        Filled with ``theta``, ``sigma_interval``, ``no_sigma``, ``colour``,
        ``oxygen``, and ``counts`` when flags are marked.

    Returns
    -------
    matplotlib.figure.Figure or None
        None without enough temperature and salinity.
    """
    if "temperature" not in ds.data_vars or "salinity" not in ds.data_vars:
        return None
    S, T, P, shown, sigma0, t_label = _masked_ts(ds, derived)
    if shown.sum() < 5:
        return None
    sat = (
        ds["oxygen_saturation_pct"].values.astype(float).ravel()
        if "oxygen_saturation_pct" in ds.data_vars
        else None
    )
    oxygen = sat is not None and bool(np.isfinite(sat[shown]).any())

    # The count colorbar's label ("log10(count)") is wider than the standard reserve.
    fig, axes, caxes = ts_axes(width_in, 3 if oxygen else 2, cbar_txt_in=0.42)
    # With flags marked, the full range takes the flagged values too, so they stay in view.
    pct = {"plow": 0.0, "phigh": 100.0} if full_range else {}
    span = np.isfinite(S) & np.isfinite(T) if full_range and flag_sources else shown
    _set_limits(
        axes,
        _nice_axis_limits(S[span], **pct),
        _nice_axis_limits(T[span], **pct),
    )
    axis_labels = {"xlabel": SALINITY_LABEL, "ylabel": t_label}
    x, y = S[shown], T[shown]

    if P is not None:
        _, norm = colorbar_norm(
            vmin=float(np.nanpercentile(P[shown], 2)),
            vmax=float(np.nanpercentile(P[shown], 98)),
        )
        plot_ts_scatter(
            axes[0],
            x,
            y,
            c=P[shown],
            cax=caxes[0],
            cmap="viridis_r",
            norm=norm,
            s=2,
            alpha=0.5,
            zorder=2,
            cbar_label=labels.variable_unit_text(ds, "pressure"),
            **axis_labels,
        )
        caxes[0].invert_yaxis()  # shallow at the top
        plot_title(axes[0], "T-S (colour = pressure)")
    else:
        caxes[0].set_visible(False)
        plot_ts_scatter(axes[0], x, y, s=2, alpha=0.4, **axis_labels)
        plot_title(axes[0], "T-S")
    counts = None
    # The dots and heat map show what masking keeps; the marks, every flagged value.
    if flag_sources is not None:
        flags = _worse_flags(ds, S.size, flag_sources)
        flags[~(np.isfinite(S) & np.isfinite(T))] = 1
        counts = draw_ts_flags(axes[0], S, T, flags=flags, markers=_FLAG_MARKERS)

    plot_ts_heatmap(axes[1], x, y, cax=caxes[1], **axis_labels)
    plot_title(axes[1], "T-S heat map")

    if oxygen:
        ok = shown & np.isfinite(sat)
        _, norm = colorbar_norm(
            vmin=float(np.nanpercentile(sat[ok], 2)),
            vmax=float(np.nanpercentile(sat[ok], 98)),
            n=11,
        )
        plot_ts_scatter(
            axes[2],
            S[ok],
            T[ok],
            c=sat[ok],
            cax=caxes[2],
            cmap="BrBG",
            norm=norm,
            s=2,
            alpha=0.5,
            zorder=2,
            cbar_label="%",
            **axis_labels,
        )
        plot_title(axes[2], "T-S (colour = O₂ sat.)")

    interval = None if sigma0 else _note_no_sigma(axes[0], ds, derived)
    for ax in axes if sigma0 else ():
        interval = draw_ts_contours(ax, sigma0)
    if record is not None:
        record.update(
            theta=sigma0 is not None,
            sigma_interval=interval,
            no_sigma=None if interval is not None else no_sigma_reason(ds, derived),
            colour="pressure" if P is not None else None,
            oxygen=oxygen,
        )
        if counts is not None:
            record["counts"] = counts
    return fig


def fig_ts_heatmap(
    ds: xr.Dataset,
    *,
    n_bins: int = 60,
    width_in: float = report_tokens.W_FULL,
    derived: DerivedFields | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S of a grid: counts per bin and median O₂ saturation per bin.

    Parameters
    ----------
    ds : xarray.Dataset
        Gridded mooring dataset.
    n_bins : int, optional
        Bins per axis.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``t_lim``, ``s_lim``, ``o2_lim``, ``sigma_interval``.

    Returns
    -------
    matplotlib.figure.Figure or None
        None with fewer than ten values.
    """
    from scipy.stats import binned_statistic_2d

    if "temperature" not in ds.data_vars or "salinity" not in ds.data_vars:
        return None

    T_insitu = ds["temperature"].values.astype(float)
    S2 = ds["salinity"].values.astype(float)
    p_grid = (
        ds["pressure"].broadcast_like(ds["temperature"]).values.astype(float)
        if "pressure" in ds.coords or "pressure" in ds.data_vars
        else None
    )
    T2, sigma0, t_label = _theta(ds, T_insitu, S2, p_grid, derived)
    T, S = T2.ravel(), S2.ravel()
    finite = np.isfinite(T) & np.isfinite(S)
    if finite.sum() < 10:
        return None

    # Axis limits from robust percentiles (1/99, padded and rounded outward) so
    # outliers don't stretch the box.  The bounds recorded for the hydro panels are
    # those of in-situ temperature, which they show.
    s_lo, s_hi = _nice_axis_limits(S[finite])
    t_lo, t_hi = _nice_axis_limits(T[finite])
    bounds: dict = {
        "t_lim": _nice_axis_limits(T_insitu.ravel()[finite]),
        "s_lim": (s_lo, s_hi),
        "o2_lim": None,
    }

    has_o2 = "oxygen_saturation_pct" in ds.data_vars
    O2 = ds["oxygen_saturation_pct"].values.astype(float).ravel() if has_o2 else None
    o2_valid = finite & np.isfinite(O2) if (O2 is not None) else np.zeros_like(finite)
    has_o2 = has_o2 and o2_valid.any()

    fig, axes, caxes = ts_axes(width_in, 2 if has_o2 else 1)
    _set_limits(axes[:1], (s_lo, s_hi), (t_lo, t_hi))
    plot_ts_heatmap(
        axes[0],
        S[finite],
        T[finite],
        bins=n_bins,
        cax=caxes[0],
        xlabel=SALINITY_LABEL,
        ylabel=t_label,
    )
    plot_title(axes[0], "Values per bin")
    with_sigma = axes[:1]

    # Median O2 saturation per T-S bin
    if has_o2 and O2 is not None:
        s_edges = np.linspace(s_lo, s_hi, n_bins + 1)
        t_edges = np.linspace(t_lo, t_hi, n_bins + 1)

        o2_med, _, _, _ = binned_statistic_2d(
            S[o2_valid],
            T[o2_valid],
            O2[o2_valid],
            statistic="median",
            bins=[s_edges, t_edges],
        )
        cnt = np.histogram2d(S[o2_valid], T[o2_valid], bins=[s_edges, t_edges])[0]
        # o2_med shape is (n_s, n_t); transpose to (n_t, n_s) for pcolormesh
        populated = cnt >= 5
        o2_masked = np.ma.masked_where(~populated | ~np.isfinite(o2_med), o2_med)

        valid_vals = o2_med[populated & np.isfinite(o2_med)]
        if valid_vals.size:
            o2_vmin = float(np.nanpercentile(valid_vals, 2))
            o2_vmax = float(np.nanpercentile(valid_vals, 98))
            bounds["o2_lim"] = (o2_vmin, o2_vmax)
            edges, norm = colorbar_norm(vmin=o2_vmin, vmax=o2_vmax, n=11)
            _set_limits(axes[1:], (s_lo, s_hi), (t_lo, t_hi))
            pc = axes[1].pcolormesh(
                s_edges,
                t_edges,
                o2_masked.T,
                cmap=clear_bad_cmap("BrBG"),
                norm=norm,
                shading="flat",
            )
            unit_colorbar(
                caxes[1],
                pc,
                unit="%",
                ticks=nice_colorbar_ticks(float(edges[0]), float(edges[-1])),
            )
            with_sigma = axes
        axes[1].set_xlabel(labels.label_text(ds, "salinity"))
        axes[1].set_ylabel(t_label)
        plot_title(axes[1], "Median O₂ saturation per T-S bin")
    interval = None if sigma0 else _note_no_sigma(axes[0], ds, derived)
    for ax in with_sigma if sigma0 else ():
        interval = draw_ts_contours(ax, sigma0)
    if record is not None:
        record.update(bounds, sigma_interval=interval)
    return fig


#: Share of a level's T-S points enclosed by its outline on the T-S by deployment figure.
TS_OUTLINE_FRACTION: float = 0.5
#: Bins of the 2-D histogram behind each outline, along S and T.
TS_OUTLINE_BINS: tuple[int, int] = (140, 135)
#: A level gets an outline and a median only with at least this many T-S points: a
#: small floor so a short but complete deployment (e.g. a two-week mooring) is kept,
#: while a level with almost no data is left out. A count, not a duration, so the
#: sampling rate does not decide it.
TS_MIN_LEVEL_POINTS: int = 24
#: Above this many level outlines the figure draws medians and lines only (a site with
#: many deployments and many variable shallow levels becomes unreadable otherwise).
TS_MAX_OUTLINES: int = 40
#: Levels whose median pressures are closer than this (dbar) are averaged for the
#: median line, so co-located instruments do not make it zigzag.
TS_COLOCATED_DBAR: float = 10.0

#: Most points drawn per deployment in the T-S point cloud, picked at random.
TS_MAX_POINTS: int = 5000

#: Seed for that pick, so a page drawn twice shows the same points.
TS_POINTS_SEED: int = 0


def _cover(limits: tuple[float, float], values: list[float]) -> tuple[float, float]:
    """Return *limits* widened (by 5 % of the span) to include every value."""
    lo, hi = limits
    vmin, vmax = min(values), max(values)
    pad = 0.05 * (max(hi, vmax) - min(lo, vmin))
    return (
        min(lo, vmin - pad) if vmin < lo else lo,
        max(hi, vmax + pad) if vmax > hi else hi,
    )


def _median_line(
    levels: list[tuple[float, float, float]],
) -> tuple[np.ndarray, np.ndarray]:
    """Return S and T through *levels* (pressure, S, T) in pressure order, co-located levels averaged."""
    levels = sorted(levels)
    groups = [[levels[0]]]
    for item in levels[1:]:
        if item[0] - groups[-1][-1][0] < TS_COLOCATED_DBAR:
            groups[-1].append(item)
        else:
            groups.append([item])
    vertices = np.array([np.mean(g, axis=0) for g in groups])
    return vertices[:, 1], vertices[:, 2]


def _concat_ts(ds: xr.Dataset, derived: DerivedFields | None) -> tuple | None:
    """Return a concatenated stack's masked S and θ, σθ on a grid, y label, short deployment names and ``cell_deployment``; None when one is missing."""
    from .helpers import short_names

    needed = ("temperature", "salinity", "cell_deployment", "deployment_name")
    if any(v not in ds.variables for v in needed):
        return None
    S = masked(ds, "salinity")
    T, sigma0, t_label = _theta(
        ds,
        masked(ds, "temperature"),
        S,
        masked(ds, "pressure") if "pressure" in ds.data_vars else None,
        derived,
    )
    names = short_names([str(n) for n in ds["deployment_name"].values])
    return S, T, sigma0, t_label, names, ds["cell_deployment"].values


def _legend_rows(used: Iterable[int]) -> int:
    """Return the rows of a deployment legend below the axes (six to a row)."""
    return -(-len(set(used)) // 6)


def _deployment_handles(names: list[str], used: Iterable[int], **style: Any) -> list:
    """Return a legend handle per deployment in *used*: its marker, color and line style, then *style*."""
    from matplotlib.lines import Line2D

    from .helpers import deployment_line, deployment_marker

    n = len(names)
    return [
        Line2D(
            [],
            [],
            marker=deployment_marker(k, n),
            label=names[k],
            **{**deployment_line(k, n), **style},
        )
        for k in used
    ]


def fig_ts_by_deployment(
    ds: xr.Dataset,
    *,
    show: str = "outlines",
    width_in: float = report_tokens.W_HALF,
    derived: DerivedFields | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S of a concatenated stack, by deployment, masked.

    Parameters
    ----------
    ds : xr.Dataset
        Concatenated stack with ``cell_deployment`` and ``deployment_name``.
    show : {"outlines", "points", "medians"}, optional
        ``"outlines"``: an outline and a median per level and deployment;
        ``"points"``: the thinned T-S points, a color per deployment;
        ``"medians"``: the level medians with interquartile whiskers.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``sigma_interval`` (``"outlines"`` also sets ``levels``, ``outlines``).

    Returns
    -------
    plt.Figure or None
        None when no level has enough data.
    """
    from .helpers import legend_below

    kinds = {
        "outlines": (_outlines_pick, _outlines_draw),
        "points": (_points_pick, _points_draw),
        "medians": (_medians_pick, _medians_draw),
    }
    if show not in kinds:
        raise ValueError(
            f"show must be 'outlines', 'points' or 'medians', not {show!r}"
        )
    got = _concat_ts(ds, derived)
    if got is None:
        return None
    pick, draw = kinds[show]
    picked = pick(ds, got)
    if picked is None:
        return None
    s_lim, t_lim, legend_rows, title, data = picked
    fig, (ax,), _ = ts_axes(width_in, colorbar=False, legend_rows=legend_rows)
    _set_limits([ax], s_lim, t_lim)
    handles, extra = draw(ax, data)
    sigma0 = got[2]
    interval = (
        draw_ts_contours(ax, sigma0) if sigma0 else _note_no_sigma(ax, ds, derived)
    )
    if record is not None:
        record.update(sigma_interval=interval, **extra)
    if legend_rows:
        legend_below(fig, handles)
    else:
        ax.legend(handles=handles, loc="best", fontsize="small")
    plot_title(ax, title)
    return fig


def _outlines_pick(ds: xr.Dataset, got: tuple) -> tuple | None:
    """Return the outlines kind's limits, legend rows, title and (cells, names, n_dep, P, t_label)."""
    S, T, _sigma0, t_label, names, cell_dep = got
    P = (
        ds["pressure"].values.astype(float)
        if "pressure" in ds and ds["pressure"].shape == T.shape
        else None
    )
    # (k, column, S, T, ok) of every level that is drawn.
    cells = []
    for j in range(cell_dep.shape[1]):
        for k in np.unique(cell_dep[:, j][cell_dep[:, j] >= 0]):
            ok = (cell_dep[:, j] == k) & np.isfinite(S[:, j]) & np.isfinite(T[:, j])
            if ok.sum() >= TS_MIN_LEVEL_POINTS:
                cells.append((int(k), j, S[ok, j], T[ok, j], ok))
    if not cells:
        return None
    s_all = np.concatenate([c[2] for c in cells])
    t_all = np.concatenate([c[3] for c in cells])
    # Axis limits from the points, widened to every level's median so no
    # median line runs off the panel.
    s_med = [float(np.median(c[2])) for c in cells]
    t_med = [float(np.median(c[3])) for c in cells]
    s_lim = _cover(_nice_axis_limits(s_all), s_med)
    t_lim = _cover(_nice_axis_limits(t_all), t_med)
    legend_rows = _legend_rows({c[0] for c in cells})
    return (
        s_lim,
        t_lim,
        legend_rows,
        "T-S by deployment",
        (cells, names, len(names), P, t_label),
    )


def _outlines_draw(ax: plt.Axes, data: tuple) -> tuple[list, dict]:
    """Draw the outlines and median lines; return the legend handles and ``levels``/``outlines``."""
    from .helpers import deployment_color, deployment_line, deployment_marker

    cells, names, n_dep, P, t_label = data
    outlines = len(cells) <= TS_MAX_OUTLINES
    if outlines:
        draw_ts_outlines(
            ax,
            [c[2] for c in cells],
            [c[3] for c in cells],
            colors=[deployment_line(c[0], n_dep)["color"] for c in cells],
            linestyles=[deployment_line(c[0], n_dep)["ls"] for c in cells],
            fraction=TS_OUTLINE_FRACTION,
            bins=TS_OUTLINE_BINS,
        )
    medians: dict[int, list[tuple[float, float, float]]] = {}
    for k, j, s, t, ok in cells:
        order = float(np.nanmedian(P[ok, j])) if P is not None else float(j)
        medians.setdefault(k, []).append(
            (order, float(np.median(s)), float(np.median(t)))
        )
    for k, levels in medians.items():
        style = deployment_line(k, n_dep)
        line_s, line_t = _median_line(levels)
        plot_ts_profiles(
            ax,
            line_s,
            line_t,
            colors=[style["color"]],
            linestyles=[style["ls"]],
            linewidth=1.8,
            alpha=0.5,
            zorder=4,
        )
        plot_ts_medians(
            ax,
            [m[1] for m in levels],
            [m[2] for m in levels],
            color=deployment_color(k, n_dep),
            marker=deployment_marker(k, n_dep),
            markersize=4.5,
            zorder=5,
            xlabel=SALINITY_LABEL,
            ylabel=t_label,
        )
    handles = _deployment_handles(names, sorted(medians), mec="black", mew=0.4)
    return handles, {"levels": len(cells), "outlines": outlines}


def _points_pick(_ds: xr.Dataset, got: tuple) -> tuple | None:
    """Return the points kind's limits, legend rows, title and the thinned points by deployment."""
    S, T, _sigma0, t_label, names, cell_dep = got
    n_dep = len(names)
    rng = np.random.default_rng(TS_POINTS_SEED)
    s_pts, t_pts, k_pts = [], [], []
    for k in range(n_dep):
        cells = cell_dep == k
        s, t = S[cells], T[cells]
        ok = np.flatnonzero(np.isfinite(s) & np.isfinite(t))
        if ok.size > TS_MAX_POINTS:
            ok = np.sort(rng.choice(ok, TS_MAX_POINTS, replace=False))
        s_pts.append(s[ok])
        t_pts.append(t[ok])
        k_pts.append(np.full(ok.size, k))
    s_all, t_all = np.concatenate(s_pts), np.concatenate(t_pts)
    if not s_all.size:
        return None
    k_all = np.concatenate(k_pts)
    order = rng.permutation(s_all.size)
    s_lim = _nice_axis_limits(s_all)
    t_lim = _nice_axis_limits(t_all)
    title = f"T-S by deployment (≤ {TS_MAX_POINTS:,} points each)"
    return (
        s_lim,
        t_lim,
        _legend_rows(np.unique(k_all)),
        title,
        (s_all, t_all, k_all, order, names, n_dep, t_label),
    )


def _points_draw(ax: plt.Axes, data: tuple) -> tuple[list, dict]:
    """Draw the thinned points, a marker-shape at a time; return the legend handles."""
    from .helpers import deployment_color, deployment_marker

    s_all, t_all, k_all, order, names, n_dep, t_label = data
    # One scatter call per marker shape; points of every deployment interleaved.
    markers = np.array([deployment_marker(k, n_dep) for k in range(n_dep)])
    colors = np.array([deployment_color(k, n_dep) for k in range(n_dep)])
    for marker in np.unique(markers):
        pick = order[markers[k_all[order]] == marker]
        plot_ts_scatter(
            ax,
            s_all[pick],
            t_all[pick],
            colors=colors[k_all[pick]],
            s=3,
            alpha=0.5,
            marker=marker,
            xlabel=SALINITY_LABEL,
            ylabel=t_label,
        )
    used = [k for k in range(n_dep) if (k_all == k).any()]
    return _deployment_handles(names, used, ls="none", ms=6), {}


def _medians_pick(_ds: xr.Dataset, got: tuple) -> tuple | None:
    """Return the medians kind's full-range limits, legend rows (0: inside), title and rows."""
    S, T, _sigma0, t_label, names, cell_dep = got
    rows = []
    for j in range(cell_dep.shape[1]):
        t, s = T[:, j], S[:, j]
        for k in np.unique(cell_dep[:, j][cell_dep[:, j] >= 0]):
            ok = np.isfinite(t) & np.isfinite(s) & (cell_dep[:, j] == k)
            if ok.sum() < 3:
                continue
            rows.append(
                (
                    int(k),
                    np.percentile(s[ok], [25, 50, 75]),
                    np.percentile(t[ok], [25, 50, 75]),
                )
            )
    if not rows:
        return None
    all_s = np.concatenate([[r[1][0], r[1][2]] for r in rows])
    all_t = np.concatenate([[r[2][0], r[2][2]] for r in rows])
    s_lim = _nice_axis_limits(all_s, plow=0.0, phigh=100.0)
    t_lim = _nice_axis_limits(all_t, plow=0.0, phigh=100.0)
    return (
        s_lim,
        t_lim,
        0,
        "T-S medians (IQR whiskers)",
        (rows, len(names), t_label, names),
    )


def _medians_draw(ax: plt.Axes, data: tuple) -> tuple[list, dict]:
    """Draw the median whiskers and the three-decimal x-axis; return the legend handles."""
    from matplotlib.ticker import FormatStrFormatter, MaxNLocator

    from .helpers import deployment_color, deployment_marker

    rows, n_dep, t_label, names = data
    for k, sq, tq in rows:
        # Whiskers from the median to each quartile.
        plot_ts_medians(
            ax,
            sq[1:2],
            tq[1:2],
            xerr=np.diff(sq)[:, None],
            yerr=np.diff(tq)[:, None],
            color=deployment_color(k, n_dep),
            marker=deployment_marker(k, n_dep),
            xlabel=SALINITY_LABEL,
            ylabel=t_label,
        )
    ax.xaxis.set_major_locator(MaxNLocator(4))
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.3f"))
    handles = _deployment_handles(
        names,
        sorted({r[0] for r in rows}),
        ls="none",
        markeredgecolor="black",
        markeredgewidth=0.4,
    )
    return handles, {}


def fig_ts_profiles(
    theta: np.ndarray,
    salinity: np.ndarray,
    names: Sequence[str],
    longitude: float | None,
    latitude: float | None,
    *,
    sigma0_levels: Sequence[float] = (),
    sigma2_levels: Sequence[float] = (),
    pressure: np.ndarray | None = None,
    pins: Sequence[Sequence[float]] | None = None,
    width_in: float = report_tokens.W_HALF,
) -> plt.Figure | None:
    """θ-S of each deployment's median profile, with σ₀ and σ₂ contours and instrument pins.

    Parameters
    ----------
    theta, salinity : numpy.ndarray
        Median θ (°C) and salinity, ``(deployment, pressure)``.
    names : sequence of str
        Deployment names.
    longitude, latitude : float or None
        Site position; None: in-situ temperature, no contours.
    sigma0_levels, sigma2_levels : sequence of float, optional
        Isopycnals (kg m⁻³).
    pressure : numpy.ndarray, optional
        Grid pressure levels (dbar).
    pins : sequence of sequence of float, optional
        Instrument mean pressures per deployment, circled.
    width_in : float, optional
        Figure width (inches).

    Returns
    -------
    matplotlib.figure.Figure or None
        None when no deployment has both θ and S.
    """
    from oceanarray.analysis.derived import potential_density_grid

    from .helpers import deployment_color, deployment_line

    ok = np.isfinite(theta) & np.isfinite(salinity)
    if not ok.any():
        return None
    fig, (ax,), _ = ts_axes(width_in, colorbar=False)
    # The full range of the medians, so a bad record stays in view.
    s_lo, s_hi = float(salinity[ok].min()), float(salinity[ok].max())
    t_lo, t_hi = float(theta[ok].min()), float(theta[ok].max())
    s_pad = max(0.1 * (s_hi - s_lo), 0.01)
    t_pad = max(0.1 * (t_hi - t_lo), 0.05)
    ax.set_xlim(s_lo - s_pad, s_hi + s_pad)
    ax.set_ylim(t_lo - t_pad, t_hi + t_pad)
    known = longitude is not None and latitude is not None
    styles = [deployment_line(k, len(names)) for k in range(theta.shape[0])]
    plot_ts_profiles(
        ax,
        salinity,
        theta,
        colors=[st["color"] for st in styles],
        linestyles=[st["ls"] for st in styles],
        legend_labels=list(names),
        linewidth=1.3,
        xlabel=SALINITY_LABEL,
        ylabel=labels.registry_label(
            "potential_temperature" if known else "temperature"
        ),
    )
    if pins is not None and pressure is not None:
        p_all = np.asarray(pressure, dtype=float)
        half = 0.5 * float(np.median(np.diff(p_all))) if p_all.size > 1 else 0.0
        for k in np.flatnonzero(ok.any(axis=1)):
            p_ok = p_all[ok[k]]
            at = [
                float(np.clip(x, p_ok.min(), p_ok.max()))
                for x in (pins[k] if k < len(pins) else ())
                if p_ok.min() - half <= x <= p_ok.max() + half
            ]
            if at:
                ax.plot(
                    np.interp(at, p_ok, salinity[k][ok[k]]),
                    np.interp(at, p_ok, theta[k][ok[k]]),
                    ls="none",
                    marker="o",
                    ms=4,
                    color=deployment_color(k, len(names)),
                    mec="black",
                    mew=0.4,
                    zorder=4,
                )
    # σ0 thin and dark, σ2 thick and light: on a T-S diagram they cross, so they
    # must differ. Each entry: levels, reference (dbar), color, line width, name.
    for levels, reference, color, width, name in (
        (sigma2_levels, 2000, "0.7", 1.2, r"$\sigma_2$"),
        (sigma0_levels, 0, "0.4", 0.6, r"$\sigma_0$"),
    ):
        if levels and known:
            draw_ts_contours(
                ax,
                functools.partial(
                    potential_density_grid,
                    latitude=latitude,
                    longitude=longitude,
                    n_grid=100,
                    reference_dbar=reference,
                ),
                levels=list(levels),
                fmt=f"{name} %g",
                color=color,
                linewidth=width,
                fontsize="small",
            )
    ax.legend(fontsize=report_tokens.ANNOT_FS, ncols=2)
    return fig


@dataclass(frozen=True)
class _SigmaContours:
    """σθ on a salinity × θ grid, with its contour interval and levels."""

    salinity: np.ndarray
    theta: np.ndarray
    sigma: np.ndarray
    interval: float
    levels: np.ndarray


def _sigma0_contours(
    s_lim: tuple[float, float],
    t_lim: tuple[float, float],
    position: tuple[float, float] | None,
    n_grid: int = 200,
) -> _SigmaContours | None:
    """Return σθ over the limits at *position*, or None (the deprecated ``sigma0_contours``)."""
    from oceanarray.analysis.derived import potential_density_grid

    limits = np.asarray([*s_lim, *t_lim], dtype=float) if position else [np.nan]
    if np.all(np.isfinite(limits)) and s_lim[1] > s_lim[0] and t_lim[1] > t_lim[0]:
        grid = potential_density_grid(s_lim, t_lim, *position, n_grid=n_grid)
        if np.isfinite(grid[2]).any():
            return _SigmaContours(
                *grid,
                *ts_panels.sigma_contour_levels(
                    float(np.nanmin(grid[2])), float(np.nanmax(grid[2]))
                ),
            )
    logger.debug("σθ contours not drawn: T-S limits %s, %s", s_lim, t_lim)
    return None


def _draw_sigma0_contours(
    ax: plt.Axes, contours: _SigmaContours | None
) -> float | None:
    """Draw *contours* at their levels, labeled, and return their interval (the deprecated ``draw_sigma0_contours``)."""
    if contours is not None:
        grid = (contours.salinity, contours.theta, contours.sigma)
        draw_ts_contours(ax, lambda *_: grid, levels=contours.levels)
        return contours.interval
    return None


def _draw_ts_diagram(
    nc_path: Any, *, flag_sources: tuple[str, ...] | None = None, **kwargs: Any
) -> plt.Figure | None:
    """Adapt the released ``draw_ts_diagram(nc_path)`` call to :func:`fig_ts_diagram`."""
    return fig_ts_diagram(
        as_dataset(nc_path),
        flag_sources=flag_sources or FLAG_SOURCES,
        full_range=True,
        **kwargs,
    )


def _draw_grid_ts_diagram(
    ds: Any, n_bins: int = 60, **kwargs: Any
) -> tuple[plt.Figure, dict] | None:
    """Adapt the released ``draw_grid_ts_diagram`` (returned ``(fig, bounds)``) to :func:`fig_ts_heatmap`."""
    bounds: dict = {}
    fig = fig_ts_heatmap(ds, n_bins=n_bins, record=bounds, **kwargs)
    return None if fig is None else (fig, bounds)


#: The released by-deployment names select `fig_ts_by_deployment`'s `show=`.
_draw_ts_points_by_deployment = functools.partial(fig_ts_by_deployment, show="points")
_draw_ts_medians = functools.partial(fig_ts_by_deployment, show="medians")


#: Released names now private, moved or renamed: each still imports, warning, until 0.8.0.
__getattr__ = _deprecated.moved_names(
    __name__,
    {
        "SigmaContours": lambda: _SigmaContours,
        "sigma0_contours": lambda: _sigma0_contours,
        "draw_sigma0_contours": lambda: _draw_sigma0_contours,
        "draw_ts_diagram": lambda: _draw_ts_diagram,
        "draw_stack_ts_diagram": lambda: fig_ts_diagram,
        "draw_grid_ts_diagram": lambda: _draw_grid_ts_diagram,
        "draw_ts_by_deployment": lambda: fig_ts_by_deployment,
        "draw_ts_points_by_deployment": lambda: _draw_ts_points_by_deployment,
        "draw_ts_medians": lambda: _draw_ts_medians,
    },
    moved=dict.fromkeys(
        (
            "SIGMA_LABEL_EDGE",
            "SIGMA_LABELS_PER_CONTOUR",
            "SIGMA_LABEL_SPACING",
            "sigma_contour_levels",
        ),
        ts_panels,
    ),
)
