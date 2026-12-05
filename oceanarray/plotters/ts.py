"""T-S diagram figures: each picks the data (masking, θ) and draws it from :mod:`.ts_panels`."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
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
from .helpers import QC_MARKER as _QC_MARKER
from .helpers import as_dataset
from .primitives import plot_title, square_axes_grid
from .ts_panels import (
    draw_ts_contours,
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


def _theta(
    ds: xr.Dataset,
    temperature: np.ndarray,
    salinity: np.ndarray,
    pressure: np.ndarray | None,
    derived: DerivedFields | None = None,
) -> tuple[np.ndarray, tuple[float, float] | None, str]:
    """Return θ where the position is known (else in-situ T), the position or None, and the y label."""
    from oceanarray.analysis.derived import mooring_position, potential_temperature_of

    if derived is not None:
        lat, lon = derived.latitude, derived.longitude
        theta = derived.theta
        if theta is not None and np.shape(theta) == np.shape(temperature):
            values = np.where(
                np.isfinite(temperature), np.asarray(theta, float), np.nan
            )
            return values, (lat, lon), labels.label_text(ds, "potential_temperature")
    else:
        lat, lon = mooring_position(ds)
    if pressure is not None and lat is not None and lon is not None:
        values = potential_temperature_of(temperature, salinity, pressure, lat, lon)
        return values, (lat, lon), labels.label_text(ds, "potential_temperature")
    return temperature, None, labels.label_text(ds, "temperature")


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

    if position is None:
        return None
    limits = np.asarray([*s_lim, *t_lim], dtype=float)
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
    if contours is None:
        return None
    S, T = contours.salinity, contours.theta
    cs = ax.contour(
        S,
        T,
        contours.sigma,
        levels=contours.levels,
        colors="0.35",
        linewidths=0.6,
        linestyles="--",
        zorder=1,
    )
    extent = np.array([[S.min(), S.max()], [T.min(), T.max()]], dtype=float)
    fmt = ts_panels._interval_format(contours.interval)
    ts_panels._label_along(ax, cs, extent, fmt, report_tokens.CLABEL_FS)
    return contours.interval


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


def _draw_sigma(
    axes: Sequence[plt.Axes],
    ds: xr.Dataset,
    derived: DerivedFields | None,
    position: tuple[float, float] | None,
) -> tuple[float | None, str | None]:
    """Draw σθ on each of *axes* from one grid, or note on the first why not; return the first's interval and the reason for none."""
    if position is not None:
        from oceanarray.analysis import derived as dv

        # Every panel shares the same limits, so the σθ grid is built once.
        xyv = dv.potential_density_grid(
            axes[0].get_xlim(), axes[0].get_ylim(), *position
        )
        interval = None
        for ax in axes:
            interval = draw_ts_contours(ax, lambda *_: xyv)
        return interval, None if interval is not None else no_sigma_reason(ds, derived)
    reason = no_sigma_reason(ds, derived)
    logger.warning(
        "%s: σθ contours not drawn on the T-S figure: %s",
        ds.attrs.get("mooring_name", "product"),
        reason,
    )
    axes[0].text(
        0.02,
        0.98,
        NO_SIGMA_NOTE.format(reason=reason),
        transform=axes[0].transAxes,
        ha="left",
        va="top",
        fontsize=report_tokens.ANNOT_FS,
        color="0.35",
        zorder=5,
    )
    return None, reason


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
            for f in (3, 4):
                combined[flags == f] = np.maximum(combined[flags == f], f)
    return combined


def _mark_flagged(
    ax: plt.Axes, S: np.ndarray, T: np.ndarray, masks: dict[str, np.ndarray]
) -> None:
    """Mark the suspect and bad values on *ax*, with a legend when there are any."""
    for (name, mask), flag in zip(masks.items(), (3, 4), strict=True):
        if mask.any():
            ax.scatter(S[mask], T[mask], label=name, **_QC_MARKER[flag])
    if any(mask.any() for mask in masks.values()):
        ax.legend(loc="best", framealpha=0.8)


def _draw_oxygen_dots(
    ax: plt.Axes,
    cax: plt.Axes,
    S: np.ndarray,
    T: np.ndarray,
    saturation: np.ndarray,
    axis_labels: dict,
    **style: Any,
) -> None:
    """Draw T-S dots colored by O₂ saturation, its 2–98 % range in 11 steps, with its colorbar."""
    _, norm = colorbar_norm(
        vmin=float(np.nanpercentile(saturation, 2)),
        vmax=float(np.nanpercentile(saturation, 98)),
        n=11,
    )
    plot_ts_scatter(
        ax,
        S,
        T,
        c=saturation,
        cax=cax,
        norm=norm,
        zorder=2,
        cbar_label="%",
        **axis_labels,
        **style,
    )


def draw_ts_diagram(
    nc_path: Path,
    *,
    width_in: float = report_tokens.W_FULL,
    derived: DerivedFields | None = None,
    flag_sources: tuple[str, ...] | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S of one instrument file: by pressure, as counts and by O₂ saturation, flagged values marked.

    Parameters
    ----------
    nc_path : Path
        Stage-3 NetCDF file.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from the file when not given.
    flag_sources : tuple of str or None, optional
        Flag-variable suffixes read for the markers.
    record : dict or None, optional
        Filled with ``theta``, ``sigma_interval``, ``no_sigma``, ``colour``, ``oxygen``, ``counts``.

    Returns
    -------
    plt.Figure or None
        None without enough temperature and salinity.
    """
    from .helpers import FLAG_SOURCES

    sources = flag_sources if flag_sources is not None else FLAG_SOURCES

    with as_dataset(nc_path) as ds:
        if "temperature" not in ds.data_vars or "salinity" not in ds.data_vars:
            return None

        T = ds["temperature"].values.astype(float)
        S = ds["salinity"].values.astype(float)
        finite = np.isfinite(T) & np.isfinite(S)
        if finite.sum() < 5:
            return None

        if "pressure" in ds.data_vars:
            C = ds["pressure"].values.astype(float)
            _cbar_unit = labels.variable_unit_text(ds, "pressure")
            cmap_sc = "viridis_r"
        else:
            C = np.arange(len(T), dtype=float)
            _cbar_unit = ""  # sample index — no unit
            cmap_sc = "plasma"

        combined_flags = _worse_flags(ds, len(T), sources)
        suspect_mask = finite & (combined_flags == 3)
        bad_mask = finite & (combined_flags == 4)
        good_mask = finite & ~suspect_mask & ~bad_mask

        has_sat = "oxygen_saturation_pct" in ds.data_vars
        sat_data = ds["oxygen_saturation_pct"].values.astype(float) if has_sat else None
        T, position, t_label = _theta(
            ds,
            T,
            S,
            ds["pressure"].values.astype(float) if "pressure" in ds.data_vars else None,
            derived,
        )
        finite = np.isfinite(T) & np.isfinite(S)
        good_mask &= finite
        suspect_mask &= finite
        bad_mask &= finite
        if finite.sum() < 5:
            return None

    from matplotlib.colors import Normalize

    ncols = 3 if has_sat else 2
    fig, _ax, _cax = ts_axes(width_in, ncols)
    ax_l, ax_r = _ax[0], _ax[1]
    ax_sat = _ax[2] if has_sat else None
    # Shared T-S axis limits (the dot plot's data range) so the heatmap and O₂
    # panels use identical axes, and one σθ grid over them.
    _sf, _tf = S[finite], T[finite]
    _sp = 0.02 * (float(np.nanmax(_sf) - np.nanmin(_sf)) + 1e-9)
    _tp = 0.02 * (float(np.nanmax(_tf) - np.nanmin(_tf)) + 1e-9)
    _s_lim = (float(np.nanmin(_sf)) - _sp, float(np.nanmax(_sf)) + _sp)
    _t_lim = (float(np.nanmin(_tf)) - _tp, float(np.nanmax(_tf)) + _tp)
    _set_limits(_ax, _s_lim, _t_lim)
    axis_labels = {"xlabel": SALINITY_LABEL, "ylabel": t_label}

    # Panel 1: T-S scatter colored by pressure (every value; flagged ones marked)
    vmin = np.nanpercentile(C[finite], 5)
    vmax = np.nanpercentile(C[finite], 95)
    plot_ts_scatter(
        ax_l,
        S[finite],
        T[finite],
        c=C[finite],
        cax=_cax[0],
        cmap=cmap_sc,
        norm=Normalize(vmin, vmax),
        zorder=2,
        cbar_label=_cbar_unit,
        **axis_labels,
    )
    if _cbar_unit:
        _cax[0].invert_yaxis()  # shallow at the top
    _mark_flagged(ax_l, S, T, {"suspect": suspect_mask, "bad": bad_mask})
    plot_title(ax_l, f"T-S (colour = {'pressure' if _cbar_unit else 'sample'})")

    # Panel 2: count heatmap (shares the dot plot's limits + matched colorbar)
    plot_ts_heatmap(ax_r, S[finite], T[finite], cax=_cax[1], **axis_labels)
    plot_title(ax_r, "T-S heat map")

    # Panel 3: T-S scatter colored by O2 saturation (when available)
    oxygen = False
    if ax_sat is not None and sat_data is not None:
        sat_finite = good_mask & np.isfinite(sat_data)
        oxygen = bool(sat_finite.any())
        if oxygen:
            _draw_oxygen_dots(
                ax_sat,
                _cax[2],
                S[sat_finite],
                T[sat_finite],
                sat_data[sat_finite],
                axis_labels,
                cmap="BrBG",
            )
        ax_sat.set(**axis_labels)
        plot_title(ax_sat, "T-S (colour = O₂ sat.)")
    interval, no_sigma = _draw_sigma(
        [ax_l, ax_r, ax_sat][: 3 if oxygen else 2], ds, derived, position
    )
    if record is not None:
        record.update(
            theta=position is not None,
            sigma_interval=interval,
            no_sigma=no_sigma,
            colour="pressure" if _cbar_unit else "sample",
            oxygen=oxygen,
            counts={3: int(suspect_mask.sum()), 4: int(bad_mask.sum())},
        )
    return fig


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


def draw_stack_ts_diagram(
    ds: xr.Dataset,
    *,
    width_in: float = report_tokens.W_FULL,
    derived: DerivedFields | None = None,
    record: dict | None = None,
    full_range: bool = False,
) -> plt.Figure | None:
    """T-S of a stack, masked: by pressure, as counts and by O₂ saturation.

    Parameters
    ----------
    ds : xr.Dataset
        Stacked mooring dataset.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``theta``, ``sigma_interval``, ``no_sigma``, ``colour``, ``oxygen``.
    full_range : bool, optional
        Axes over every value, not the 1–99 % range.

    Returns
    -------
    plt.Figure or None
        None without enough temperature and salinity.
    """
    if "temperature" not in ds.data_vars or "salinity" not in ds.data_vars:
        return None

    S_all = masked(ds, "salinity")
    T_all, position, t_label = _theta(
        ds,
        masked(ds, "temperature"),
        S_all,
        ds["pressure"].values.astype(float) if "pressure" in ds.data_vars else None,
        derived,
    )

    T_flat = T_all.ravel()
    S_flat = S_all.ravel()

    # Pressure: nominal and interpolated values (7, 8) are kept.
    P_flat = masked(ds, "pressure").ravel() if "pressure" in ds.data_vars else None

    finite = np.isfinite(T_flat) & np.isfinite(S_flat)
    if P_flat is not None:
        finite &= np.isfinite(P_flat)
    if finite.sum() < 5:
        return None

    # O2 saturation: optional third panel.
    sat = (
        ds["oxygen_saturation_pct"].values.astype(float).ravel()
        if "oxygen_saturation_pct" in ds.data_vars
        else None
    )
    has_sat = sat is not None and np.isfinite(sat).any()
    ncols = 3 if has_sat else 2
    # The count colorbar's label ("log10(count)") is wider than the standard reserve.
    fig, _ax, _cax = ts_axes(width_in, ncols, cbar_txt_in=0.42)
    ax_scatter, ax_heat = _ax[0], _ax[1]
    # Shared limits (1/99 percentiles unless full_range, padded and rounded outward);
    # the heatmap matches, and one σθ grid covers them.
    pct = {"plow": 0.0, "phigh": 100.0} if full_range else {}
    _set_limits(
        _ax,
        _nice_axis_limits(S_flat[finite], **pct),
        _nice_axis_limits(T_flat[finite], **pct),
    )
    axis_labels = {"xlabel": SALINITY_LABEL, "ylabel": t_label}

    # --- Left panel: T-S scatter colored by pressure ---
    if P_flat is not None:
        pv = P_flat[finite]
        _, norm_p = colorbar_norm(
            vmin=float(np.nanpercentile(pv, 2)),
            vmax=float(np.nanpercentile(pv, 98)),
        )
        plot_ts_scatter(
            ax_scatter,
            S_flat[finite],
            T_flat[finite],
            c=pv,
            cax=_cax[0],
            cmap="viridis_r",
            norm=norm_p,
            s=2,
            alpha=0.5,
            zorder=2,
            cbar_label=labels.variable_unit_text(ds, "pressure"),
            **axis_labels,
        )
        _cax[0].invert_yaxis()  # shallow at the top
    else:
        _cax[0].set_visible(False)  # no pressure → no colorbar
        plot_ts_scatter(
            ax_scatter, S_flat[finite], T_flat[finite], s=2, alpha=0.4, **axis_labels
        )
    plot_title(ax_scatter, "T-S (colour = pressure)")

    # --- Middle panel: count heatmap (shares the scatter's limits) ---
    plot_ts_heatmap(ax_heat, S_flat[finite], T_flat[finite], cax=_cax[1], **axis_labels)
    plot_title(ax_heat, "T-S heat map")

    # --- Right panel: T-S scatter colored by O2 saturation ---
    if has_sat:
        sat_finite = finite & np.isfinite(sat)
        _draw_oxygen_dots(
            _ax[2],
            _cax[2],
            S_flat[sat_finite],
            T_flat[sat_finite],
            sat[sat_finite],
            axis_labels,
            cmap="BrBG",
            s=2,
            alpha=0.5,
        )
        plot_title(_ax[2], "T-S (colour = O₂ sat.)")
    interval, no_sigma = _draw_sigma(_ax, ds, derived, position)
    if record is not None:
        record.update(
            theta=position is not None,
            sigma_interval=interval,
            no_sigma=no_sigma,
            colour="pressure" if P_flat is not None else None,
            oxygen=has_sat,
        )
    return fig


def draw_grid_ts_diagram(
    ds: xr.Dataset,
    n_bins: int = 60,
    *,
    width_in: float = report_tokens.W_FULL,
    derived: DerivedFields | None = None,
) -> tuple[plt.Figure, dict] | None:
    """T-S of a grid: counts per bin and median O₂ saturation per bin.

    Parameters
    ----------
    ds : xr.Dataset
        Gridded mooring dataset.
    n_bins : int
        Bins per axis.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.

    Returns
    -------
    tuple of (plt.Figure, dict) or None
        The figure and ``t_lim``, ``s_lim``, ``o2_lim``, ``sigma_interval``.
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
    T2, position, t_label = _theta(ds, T_insitu, S2, p_grid, derived)
    T, S = T2.ravel(), S2.ravel()
    finite = np.isfinite(T) & np.isfinite(S)
    if finite.sum() < 10:
        return None

    # Axis limits from robust percentiles (1/99, padded and rounded outward) so
    # outliers don't stretch the box.  The bounds returned for the hydro panels are
    # those of in-situ temperature, which they show.
    s_lo, s_hi = _nice_axis_limits(S[finite])
    t_lo, t_hi = _nice_axis_limits(T[finite])
    insitu = T_insitu.ravel()[finite]
    ts_bounds: dict = {
        "t_lim": _nice_axis_limits(insitu),
        "s_lim": (s_lo, s_hi),
        "o2_lim": None,
    }

    has_o2 = "oxygen_saturation_pct" in ds.data_vars
    O2 = ds["oxygen_saturation_pct"].values.astype(float).ravel() if has_o2 else None
    o2_valid = finite & np.isfinite(O2) if (O2 is not None) else np.zeros_like(finite)
    has_o2 = has_o2 and o2_valid.any()

    ncols = 2 if has_o2 else 1
    fig, _ax, _cax = ts_axes(width_in, ncols)
    axes = list(_ax)
    _set_limits(axes[:1], (s_lo, s_hi), (t_lo, t_hi))

    # Panel 1: count heatmap (shares the data limits + matched colorbar)
    plot_ts_heatmap(
        axes[0],
        S[finite],
        T[finite],
        bins=n_bins,
        cax=_cax[0],
        xlabel=SALINITY_LABEL,
        ylabel=t_label,
    )
    plot_title(axes[0], "Values per bin")
    with_sigma = axes[:1]

    # Panel 2: median O2 saturation per T-S bin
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
            ts_bounds["o2_lim"] = (o2_vmin, o2_vmax)
            bounds, norm = colorbar_norm(vmin=o2_vmin, vmax=o2_vmax, n=11)
            cmap = clear_bad_cmap("BrBG")
            _set_limits(axes[1:], (s_lo, s_hi), (t_lo, t_hi))
            pc = axes[1].pcolormesh(
                s_edges,
                t_edges,
                o2_masked.T,
                cmap=cmap,
                norm=norm,
                shading="flat",
            )
            unit_colorbar(
                _cax[1],
                pc,
                unit="%",
                ticks=nice_colorbar_ticks(float(bounds[0]), float(bounds[-1])),
            )
            with_sigma = axes
        axes[1].set_xlabel(labels.label_text(ds, "salinity"))
        axes[1].set_ylabel(t_label)
        plot_title(axes[1], "Median O₂ saturation per T-S bin")
    ts_bounds["sigma_interval"], _ = _draw_sigma(with_sigma, ds, derived, position)
    return fig, ts_bounds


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
    """Return a concatenated stack's masked S and θ, position, y label, short deployment names and ``cell_deployment``; None when one is missing."""
    from .helpers import short_names

    needed = ("temperature", "salinity", "cell_deployment", "deployment_name")
    if any(v not in ds.variables for v in needed):
        return None
    S = masked(ds, "salinity")
    T, position, t_label = _theta(
        ds,
        masked(ds, "temperature"),
        S,
        masked(ds, "pressure") if "pressure" in ds.data_vars else None,
        derived,
    )
    names = short_names([str(n) for n in ds["deployment_name"].values])
    return S, T, position, t_label, names, ds["cell_deployment"].values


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


def draw_ts_by_deployment(
    ds: xr.Dataset,
    *,
    width_in: float = report_tokens.W_HALF,
    derived: DerivedFields | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S of a concatenated stack: an outline and a median per level and deployment, masked.

    Parameters
    ----------
    ds : xr.Dataset
        Concatenated stack with ``cell_deployment`` and ``deployment_name``.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``levels``, ``outlines``, ``sigma_interval``.

    Returns
    -------
    plt.Figure or None
        None when no level has enough data.
    """
    from .helpers import (
        deployment_color,
        deployment_line,
        deployment_marker,
        legend_below,
    )

    got = _concat_ts(ds, derived)
    if got is None:
        return None
    S, T, position, t_label, names, cell_dep = got
    P = (
        ds["pressure"].values.astype(float)
        if "pressure" in ds and ds["pressure"].shape == T.shape
        else None
    )
    n_dep = len(names)

    # (k, column, S, T) of every level that is drawn.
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
    s_lim = _cover(_nice_axis_limits(s_all, plow=0.0, phigh=100.0), s_med)
    t_lim = _cover(_nice_axis_limits(t_all, plow=0.0, phigh=100.0), t_med)

    fig, (ax,), _ = ts_axes(
        width_in, colorbar=False, legend_rows=_legend_rows({c[0] for c in cells})
    )
    _set_limits([ax], s_lim, t_lim)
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
            solid_capstyle="round",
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
    interval, _ = _draw_sigma([ax], ds, derived, position)
    if record is not None:
        record.update(levels=len(cells), outlines=outlines, sigma_interval=interval)
    legend_below(fig, _deployment_handles(names, sorted(medians), mec="black", mew=0.4))
    plot_title(ax, "T-S by deployment")
    return fig


def draw_ts_points_by_deployment(
    ds: xr.Dataset,
    *,
    width_in: float = report_tokens.W_HALF,
    derived: DerivedFields | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """T-S points of a concatenated stack, a color per deployment, thinned and masked.

    Parameters
    ----------
    ds : xr.Dataset
        Concatenated stack with ``cell_deployment`` and ``deployment_name``.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``sigma_interval``.

    Returns
    -------
    plt.Figure or None
        None with no value left.
    """
    from .helpers import deployment_color, deployment_marker, legend_below

    got = _concat_ts(ds, derived)
    if got is None:
        return None
    S, T, position, t_label, names, cell_dep = got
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
    fig, (ax,), _ = ts_axes(
        width_in, colorbar=False, legend_rows=_legend_rows(np.unique(k_all))
    )
    _set_limits(
        [ax],
        _nice_axis_limits(s_all, plow=0.0, phigh=100.0),
        _nice_axis_limits(t_all, plow=0.0, phigh=100.0),
    )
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
    interval, _ = _draw_sigma([ax], ds, derived, position)
    if record is not None:
        record["sigma_interval"] = interval
    used = [k for k in range(n_dep) if (k_all == k).any()]
    legend_below(fig, _deployment_handles(names, used, ls="none", ms=6))
    plot_title(ax, f"T-S by deployment (≤ {TS_MAX_POINTS:,} points each)")
    return fig


def draw_ts_medians(
    ds: xr.Dataset,
    *,
    width_in: float = report_tokens.W_HALF,
    derived: DerivedFields | None = None,
    record: dict | None = None,
) -> plt.Figure | None:
    """Median T-S of each level and deployment with interquartile whiskers, masked.

    Parameters
    ----------
    ds : xr.Dataset
        Concatenated stack with ``cell_deployment`` and ``deployment_name``.
    width_in : float, optional
        Figure width (inches).
    derived : DerivedFields or None, optional
        The page's position and θ; read from *ds* when not given.
    record : dict or None, optional
        Filled with ``sigma_interval``.

    Returns
    -------
    plt.Figure or None
        None when no level has both temperature and salinity.
    """
    from matplotlib.ticker import FormatStrFormatter, MaxNLocator

    from .helpers import deployment_color, deployment_marker

    got = _concat_ts(ds, derived)
    if got is None:
        return None
    S, T, position, t_label, names, cell_dep = got
    n_dep = len(names)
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
    fig, (ax,), _ = ts_axes(width_in, colorbar=False)
    _set_limits(
        [ax],
        _nice_axis_limits(all_s, plow=0.0, phigh=100.0),
        _nice_axis_limits(all_t, plow=0.0, phigh=100.0),
    )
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
    interval, _ = _draw_sigma([ax], ds, derived, position)
    if record is not None:
        record["sigma_interval"] = interval
    ax.xaxis.set_major_locator(MaxNLocator(4))
    ax.xaxis.set_major_formatter(FormatStrFormatter("%.3f"))
    ax.legend(
        handles=_deployment_handles(
            names,
            sorted({r[0] for r in rows}),
            ls="none",
            markeredgecolor="black",
            markeredgewidth=0.4,
        ),
        loc="best",
        fontsize="small",
    )
    plot_title(ax, "T-S medians (IQR whiskers)")
    return fig


#: Released names now private or moved: each still imports, warning, until 0.8.0.
__getattr__ = _deprecated.moved_names(
    __name__,
    {
        "SigmaContours": lambda: _SigmaContours,
        "sigma0_contours": lambda: _sigma0_contours,
        "draw_sigma0_contours": lambda: _draw_sigma0_contours,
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
