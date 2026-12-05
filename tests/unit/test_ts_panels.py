"""T-S panels: argument meanings and nothing-to-draw cases, on the dune2 MicroCAT."""

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import xarray as xr

from oceanarray.plotters.ts_panels import plot_ts_heatmap, plot_ts_scatter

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
