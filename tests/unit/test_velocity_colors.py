"""Velocity sections: one colormap, one percentile limit, arrows only where the range is cut."""

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pytest
import xarray as xr

from oceanarray.config import parameters as params
from oceanarray.plotters import draw_adcp_velocity
from oceanarray.plotters.colorbars import colorbar_extend
from oceanarray.plotters.helpers import VELOCITY_CMAP, symmetric_limit
from oceanarray.plotters.ticks import direction_ticks
from oceanarray.plotters.timeseries import draw_grid_velocity_stacked

_FIX = Path(__file__).parent.parent / "fixtures"
_ADCP = _FIX / "adcp" / "dsG2_adcp_stage3_knockdown.nc"
_GRID = _FIX / "proc" / "dune2_1_2026" / "dune2_1_2026_grid.nc"


def _velocity_meshes(fig):
    """The velocity panels' meshes, not the colorbars' own."""
    return [
        c
        for ax in fig.axes
        if not hasattr(ax, "_colorbar")
        for c in ax.collections
        if c.cmap.name == VELOCITY_CMAP
    ]


def test_symmetric_limit_takes_the_2nd_and_98th_percentiles():
    with xr.open_dataset(_GRID) as ds:
        east = ds["east_velocity"].values
    lo, hi = np.nanpercentile(east, params.VELOCITY_PERCENTILES)
    assert params.VELOCITY_PERCENTILES == (2.0, 98.0)
    assert symmetric_limit(east) == pytest.approx(max(abs(lo), abs(hi)))


def test_adcp_velocity_arrows_mark_only_the_cut_ends():
    fig = draw_adcp_velocity(str(_ADCP))
    meshes = _velocity_meshes(fig)
    assert meshes and VELOCITY_CMAP == "RdBu_r"
    for mesh in meshes:
        b = mesh.norm.boundaries
        assert b[0] == pytest.approx(-b[-1])
        assert mesh.colorbar.extend == colorbar_extend(mesh.get_array(), b[0], b[-1])
        assert mesh.norm.extend == mesh.colorbar.extend
    plt.close(fig)


def test_grid_velocity_shares_one_cut_colorbar():
    with xr.open_dataset(_GRID) as ds:
        ds = ds.load()
    fig = draw_grid_velocity_stacked(ds)
    meshes = _velocity_meshes(fig)
    assert len(meshes) == 3
    values = np.concatenate([np.ravel(m.get_array()) for m in meshes])
    b = meshes[0].norm.boundaries
    assert b[-1] >= symmetric_limit(values) and b[0] == pytest.approx(-b[-1])
    assert meshes[-1].colorbar.extend == colorbar_extend(values, b[0], b[-1])
    assert meshes[-1].norm.extend == meshes[-1].colorbar.extend
    plt.close(fig)


def test_direction_ticks_use_a_compass_step():
    assert direction_ticks().tolist() == [0, 90, 180, 270, 360]
    assert direction_ticks(0, 90).tolist() == [0, 30, 60, 90]
    assert direction_ticks(100, 250).tolist() == [120, 150, 180, 210, 240]
    assert direction_ticks(max_ticks=9).tolist() == [
        0,
        45,
        90,
        135,
        180,
        225,
        270,
        315,
        360,
    ]


def test_adcp_direction_colorbar_ticks_on_the_compass_step():
    """The ADCP figure's direction colorbar ticks every 90°, not every other color level."""
    with xr.open_dataset(_ADCP) as ds:
        fig = draw_adcp_velocity(ds)
    try:
        bars = [ax for ax in fig.axes if "°" in (ax.get_title() + ax.get_ylabel())]
        ticks = [t for ax in bars for t in ax.get_yticks() if 0 <= t <= 360]
        assert ticks and all(t % 90 == 0 for t in ticks)
    finally:
        plt.close(fig)


def test_site_symmetric_limit_moved_to_helpers():
    """plotters.site.symmetric_limit still imports, warning, and is the helpers one."""
    from oceanarray.plotters import site

    with xr.open_dataset(_GRID) as ds:
        east = ds["east_velocity"].values
    with pytest.warns(DeprecationWarning):
        moved = site.symmetric_limit
    assert moved(east) == symmetric_limit(east)


def _flmb_site() -> xr.Dataset:
    """The FLMB 2016/2017 stacks joined into one site record (as the gridder takes)."""
    import contextlib
    import io
    import warnings

    from oceanarray.pipeline.concat import concat

    stacks = []
    for year in (2016, 2017):
        with xr.open_dataset(
            _FIX / "proc" / "flmb_overlap" / f"FLMB_{year}_stack.nc", engine="netcdf4"
        ) as ds:
            stacks.append(ds.load())
    with warnings.catch_warnings(), contextlib.redirect_stdout(io.StringIO()):
        warnings.simplefilter("ignore")
        return concat(stacks, name="FLMB")


def test_every_section_panel_shows_arrows_where_cut():
    """A plain section panel (no ``limit``) now gets arrows where its data pass the colours."""
    from matplotlib.collections import QuadMesh

    from oceanarray.analysis import site as asite
    from oceanarray.pipeline.grid import grid
    from oceanarray.plotters.site import draw_site_sections

    out = grid(_flmb_site(), pmin=1700, pmax=2600, dp=50)
    bins = asite.display_bins(out["time"].values, out["deployment_index"].values, "7D")
    shown = asite.display_means(out, bins)
    fig = draw_site_sections(
        [{"data": shown["temperature"].values, "title": "T", "cmap": "viridis"}],
        bins.centers,
        out["pressure"].values,
        bins.edges,
        bins.owner,
    )
    mesh = next(c for ax in fig.axes for c in ax.collections if isinstance(c, QuadMesh))
    b = mesh.norm.boundaries
    assert mesh.colorbar.extend == colorbar_extend(mesh.get_array(), b[0], b[-1])
    assert mesh.norm.extend == mesh.colorbar.extend
    # The 5/95 default colours leave the tails cut, so a plain panel shows arrows.
    assert mesh.colorbar.extend != "neither"
    plt.close(fig)
