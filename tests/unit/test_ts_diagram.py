"""The two-panel T-S figure on an instrument file and a stack, and the renamed T-S figures."""

import importlib
import re
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pytest
import xarray as xr

from oceanarray import _deprecated
from oceanarray.plotters import ts
from oceanarray.plotters.helpers import FLAG_SOURCES

_PROC = Path(__file__).parents[1] / "fixtures" / "proc"
#: An egM2 2018 MicroCAT with one suspect salinity.
_MICROCAT = (
    _PROC / "egM2_concat" / "egM2_2018" / "microcat" / "egM2_2018_13220_stage3.nc"
)
_STACK = _PROC / "dune2_1_2026" / "dune2_1_2026_stack.nc"
_GRID = _PROC / "dune2_1_2026" / "dune2_1_2026_grid.nc"


def _dots(fig: plt.Figure) -> int:
    """Return the number of dots in the left panel's first scatter."""
    return len(fig.axes[0].collections[0].get_offsets())


def test_instrument_page_marks_the_suspect_value_and_counts_it():
    """With flag_sources the suspect salinity is marked, kept in the dots and counted."""
    ds = xr.load_dataset(_MICROCAT)
    record = {}
    fig = ts.fig_ts_diagram(ds, flag_sources=FLAG_SOURCES, record=record)
    try:
        assert record["counts"] == {3: 1, 4: 0}
        assert [t.get_text() for t in fig.axes[0].get_legend().get_texts()] == [
            "suspect"
        ]
        assert _dots(fig) == int(np.isfinite(ds["salinity"].values).sum())
    finally:
        plt.close(fig)


def test_a_bad_value_is_hidden_from_the_dots_and_marked():
    """Flag 4 leaves the dots and the counts (masking) but is still marked."""
    ds = xr.load_dataset(_MICROCAT)
    ds["temperature_qc"][10] = 4
    record = {}
    fig = ts.fig_ts_diagram(ds, flag_sources=FLAG_SOURCES, record=record)
    try:
        assert record["counts"] == {3: 1, 4: 1}
        assert _dots(fig) == int(np.isfinite(ds["salinity"].values).sum()) - 1
    finally:
        plt.close(fig)


def test_the_stack_page_marks_nothing_and_records_no_counts():
    """Without flag_sources: no marks, no legend, no ``counts``."""
    record = {}
    fig = ts.fig_ts_diagram(xr.load_dataset(_STACK), record=record)
    try:
        assert "counts" not in record
        assert fig.axes[0].get_legend() is None
        assert set(record) == {
            "theta",
            "sigma_interval",
            "no_sigma",
            "colour",
            "oxygen",
        }
    finally:
        plt.close(fig)


def test_without_pressure_one_color_and_no_colorbar():
    """No pressure: the dots take one color, the colorbar strip is hidden."""
    ds = xr.load_dataset(_MICROCAT).drop_vars("pressure", errors="ignore")
    record = {}
    fig = ts.fig_ts_diagram(ds, record=record)
    try:
        assert record["colour"] is None
        assert fig.axes[0].collections[0].get_array() is None
        assert not fig.axes[1].get_visible()
    finally:
        plt.close(fig)


def test_the_heatmap_puts_its_bounds_in_record():
    """``fig_ts_heatmap`` returns a figure; the bounds the grid page reads are in record."""
    grid = xr.load_dataset(_PROC / "dune2_1_2026" / "dune2_1_2026_grid.nc")
    record = {}
    fig = ts.fig_ts_heatmap(grid, record=record)
    try:
        assert isinstance(fig, plt.Figure)
        assert set(record) == {"t_lim", "s_lim", "o2_lim", "sigma_interval"}
    finally:
        plt.close(fig)


@pytest.mark.parametrize(
    ("module", "old", "new"),
    [
        ("oceanarray.plotters.ts", "draw_stack_ts_diagram", "fig_ts_diagram"),
        ("oceanarray.plotters.ts", "draw_ts_by_deployment", "fig_ts_by_deployment"),
        ("oceanarray.plotters.site", "draw_site_ts", "fig_ts_profiles"),
        ("oceanarray.plotters", "draw_stack_ts_diagram", "fig_ts_diagram"),
    ],
)
def test_an_old_figure_name_warns_and_is_the_new_function(module, old, new):
    """Each old name warns, naming its replacement, and gives the new function; its def is gone."""
    key = f"{module}.{old}"
    with pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))):
        got = getattr(importlib.import_module(module), old)
    assert got is getattr(ts, new)
    assert old not in vars(importlib.import_module(module))


def test_the_renamed_figures_keep_their_old_call_shapes():
    """draw_ts_diagram opens a path and marks flags; draw_grid_ts_diagram returns (fig, bounds)."""
    rec: dict = {}
    with pytest.warns(DeprecationWarning):
        fig = ts.draw_ts_diagram(_MICROCAT, record=rec)
    assert fig is not None
    assert "counts" in rec
    plt.close(fig)
    with pytest.warns(DeprecationWarning):
        fig, bounds = ts.draw_grid_ts_diagram(xr.load_dataset(_GRID), 40)
    assert {"t_lim", "s_lim", "o2_lim"} <= set(bounds)
    plt.close(fig)
