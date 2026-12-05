"""T-S panels: argument meanings and nothing-to-draw cases, on the dune2 MicroCAT."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from oceanarray.plotters.colorbars import colorbar_extend, unit_colorbar
from oceanarray.plotters.helpers import FLAG_SOURCES
from oceanarray.plotters.ts import fig_ts_diagram, ts_axes
from oceanarray.plotters.ts_panels import (
    draw_ts_contours,
    plot_ts_heatmap,
    plot_ts_scatter,
)

_MICROCAT = (
    Path(__file__).parents[1]
    / "fixtures"
    / "proc"
    / "dune2_1_2026"
    / "microcat"
    / "dune2_1_2026_2941_stage3.nc"
)


def test_scatter_takes_one_color_and_keeps_matplotlibs_order():
    """``color=`` is one color for every dot (not values), drawn at zorder 1 like ``scatter``."""
    ds = xr.load_dataset(_MICROCAT)
    fig, ax = plt.subplots()
    try:
        out = plot_ts_scatter(ax, "salinity", "temperature", data=ds, color="red")
        dots = ax.collections[0]
        assert out is None
        assert dots.get_zorder() == 1
        assert np.allclose(dots.get_facecolor()[:, :3], [1.0, 0.0, 0.0])
    finally:
        plt.close(fig)


def test_a_panel_sets_the_labels_the_caller_gives():
    """Labels come from the caller now: the panel sets the axis titles and colorbar title it is passed."""
    ds = xr.load_dataset(_MICROCAT)
    fig, ax = plt.subplots()
    cax = fig.add_axes((0.92, 0.1, 0.02, 0.8))
    try:
        plot_ts_scatter(
            ax,
            "salinity",
            "temperature",
            c="pressure",
            data=ds,
            cax=cax,
            cmap="viridis",
            xlabel="Salinity (PSU)",
            ylabel="Temperature (°C)",
            cbar_label="dbar",
        )
        assert ax.get_xlabel() == "Salinity (PSU)"
        assert ax.get_ylabel() == "Temperature (°C)"
        assert cax.get_title() == "dbar"
    finally:
        plt.close(fig)


def test_panels_return_none_with_no_point_to_draw():
    """Limits away from the MicroCAT's values, or its values made NaN: no mesh, no dots, no error."""
    ds = xr.load_dataset(_MICROCAT)
    fig, (ax_heat, ax_dots) = plt.subplots(1, 2)
    cax = fig.add_axes((0.92, 0.1, 0.02, 0.8))
    try:
        ax_heat.set(xlim=(0.0, 1.0), ylim=(30.0, 31.0))
        assert plot_ts_heatmap(ax_heat, "salinity", "temperature", data=ds) is None
        nan = ds["salinity"].values * np.nan
        assert (
            plot_ts_scatter(ax_dots, nan, nan, c=nan, cmap="viridis", cax=cax) is None
        )
        assert not ax_heat.collections and not ax_dots.collections
    finally:
        plt.close(fig)


def test_ts_axes_and_contours_give_the_look():
    """Square panels with top and right axes off; solid σ lines behind the heat map, seen through its empty bins."""
    from oceanarray.analysis.derived import potential_density_grid

    ds = xr.load_dataset(_MICROCAT)
    fig, axes, caxes = ts_axes(6.0, 2)
    try:
        ax = axes[0]
        ax.set(xlim=(34.6, 35.3), ylim=(-0.5, 8.5))
        mesh = plot_ts_heatmap(ax, "salinity", "temperature", data=ds, cax=caxes[0])
        assert draw_ts_contours(
            ax, lambda x, y: potential_density_grid(x, y, 60.0, -30.0)
        )
        lines = ax.collections[-1]
        assert lines.get_zorder() < mesh.get_zorder()
        assert lines.get_linestyle()[0][1] is None
        assert mesh.get_cmap().get_bad()[3] == 0
        assert not ax.spines["top"].get_visible()
        assert not ax.spines["right"].get_visible()
        box = ax.get_position()
        width, height = fig.get_size_inches()
        assert np.isclose(box.width * width, box.height * height)
    finally:
        plt.close(fig)


def test_colorbar_marks_only_the_ends_the_data_pass():
    """5–95 % limits on the dune2 temperature clip both ends; the full range clips neither."""
    ds = xr.load_dataset(_MICROCAT)
    temp = ds["temperature"].values
    lo, hi = np.nanpercentile(temp, [5, 95])
    assert colorbar_extend(temp, lo, hi) == "both"
    assert colorbar_extend(temp, np.nanmin(temp), hi) == "max"
    assert colorbar_extend(temp, lo, np.nanmax(temp)) == "min"
    assert colorbar_extend(temp, np.nanmin(temp), np.nanmax(temp)) == "neither"
    assert colorbar_extend(np.full(3, np.nan), 0, 1) == "neither"
    fig, (ax, cax) = plt.subplots(1, 2)
    try:
        dots = ax.scatter(ds["salinity"], temp, c=temp, vmin=lo, vmax=np.nanmax(temp))
        assert unit_colorbar(cax, dots).extend == "min"
    finally:
        plt.close(fig)


def test_instrument_figure_full_range_keeps_every_value_in_view():
    """With flags marked and ``full_range``, the axes cover every finite S and T (dune2 MicroCAT)."""
    ds = xr.load_dataset(_MICROCAT)
    s, t = ds["salinity"].values, ds["temperature"].values
    fig = fig_ts_diagram(ds, flag_sources=FLAG_SOURCES, full_range=True)
    tight = fig_ts_diagram(ds, flag_sources=FLAG_SOURCES)
    try:
        (x0, x1), (y0, y1) = fig.axes[0].get_xlim(), fig.axes[0].get_ylim()
        assert x0 <= np.nanmin(s) and x1 >= np.nanmax(s)
        assert y0 <= np.nanmin(t) and y1 >= np.nanmax(t)
        assert tight.axes[0].get_ylim()[0] > y0
    finally:
        plt.close(fig)
        plt.close(tight)
