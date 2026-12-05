"""Public names that now say what they hold: the 0.6.2 names and keywords warn until 0.8.0 and do the same.

Run on the committed dune2_1_2026, egM2 and OSNAP files. Each adapter is checked
against what 0.6.2 returned for the same input.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
import xarray as xr
import yaml

import oceanarray as oa
from oceanarray import _deprecated, inspect, logger, originator_flags, plotters
from oceanarray.analysis import spectral
from oceanarray.analysis.clock import offsets
from oceanarray.cli import build_parser
from oceanarray.mooring.instruments import resolve_hab
from oceanarray.mooring.location import latitude_text, longitude_text
from oceanarray.pipeline import raw_files
from oceanarray.pipeline.gridders import filters, rapid_interp
from oceanarray.plotters import (
    animation,
    colorbars,
    current,
    diagnostic,
    primitives,
    spectrum,
)
from oceanarray.readers import read_nortek_csv, sbe
from oceanarray.reports import combine_mooring_pdf

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
PROC = FIXTURES / "proc"
DUNE2 = PROC / "dune2_1_2026"
DUNE2_YAML = DUNE2 / "dune2_1_2026.mooring.yaml"
GRID = DUNE2 / "dune2_1_2026_grid.nc"
STACK = DUNE2 / "dune2_1_2026_stack.nc"
MICROCAT = DUNE2 / "microcat" / "dune2_1_2026_2941_stage3.nc"
AQUADOPP_STAGE1 = DUNE2 / "aquadopp" / "dune2_1_2026_9920_stage1.nc"
AQUADOPP = DUNE2 / "aquadopp" / "dune2_1_2026_9920_stage3.nc"
RAW_ASC = FIXTURES / "raw" / "dune2_1_2026" / "microcat" / "2941_recovery.asc"
CF7_MCTD = FIXTURES / "raw" / "osnap" / "CF7_MCTD_2020_22225_50m.nc"

#: The dune2 mooring latitude (``65 43.913``) and longitude, in decimal degrees.
LAT, LON = 65.73188333333333, -27.8


def _old_and_new(key, old, new):
    """Return ``(old(), new())``: *old* warns once with *key*'s message, *new* not at all."""
    with pytest.warns(DeprecationWarning) as caught:
        before = old()
    assert [str(w.message) for w in caught].count(_deprecated.message(key)) == 1
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "error", message=".*removed in 0.8.0", category=DeprecationWarning
        )
        after = new()
    return before, after


def _grid() -> xr.Dataset:
    return xr.load_dataset(GRID)


def _grid_temperature() -> tuple[np.ndarray, np.ndarray]:
    """The dune2 grid temperature on (pressure, time), and its pressures."""
    g = _grid()
    return g["temperature"].transpose("pressure", "time").values, g["pressure"].values


def _texts(fig) -> list[str]:
    """Every text and title of *fig*, then close it."""
    out = [t.get_text() for ax in fig.axes for t in [*ax.texts, ax.title]]
    plt.close(fig)
    return out


def _dt_seconds(ds: xr.Dataset) -> float:
    return float(np.median(np.diff(ds["time"].values)) / np.timedelta64(1, "s"))


def _spectrum(**kw):
    g = _grid()
    return _texts(spectrum.draw_spectrum(g["temperature"], _dt_seconds(g), **kw))


def _velocities() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """East and north velocity of the dune2 stack, its time steps (s) and level pressures."""
    s = xr.load_dataset(STACK)
    steps = np.diff(s["time"].values) / np.timedelta64(1, "s")
    pressure = np.nanmedian(s["pressure"].transpose("time", "N_LEVELS").values, axis=0)
    return s["east_velocity"].values, s["north_velocity"].values, steps, pressure


def _vector(**kw) -> list:
    east, north, steps, pressure = _velocities()
    return current.progressive_vector(east, north, pressure=pressure, **kw)


def _same_trajectories(a, b):
    assert len(a) == len(b) > 0
    for (pa, xa, ya), (pb, xb, yb) in zip(a, b, strict=True):
        assert pa == pb
        np.testing.assert_array_equal(xa, xb)
        np.testing.assert_array_equal(ya, yb)


def _roses(**kw) -> int:
    s = xr.load_dataset(STACK)
    fig, n = current.draw_rose_grid(s, **kw)
    plt.close(fig)
    return n


def _panel(**kw) -> np.ndarray:
    values, pressure = _grid_temperature()
    fig, ax = plt.subplots()
    time = _grid()["time"].values
    pc = primitives.pcolormesh_panel(
        fig, ax, time=time, pressure=pressure, title="T", **kw
    )
    out = np.asarray(pc.get_array())
    plt.close(fig)
    return out


def _stage1_pressure() -> np.ndarray:
    """The dune2 Aquadopp's stage-1 pressure: on deck, then at depth (two modes)."""
    return xr.load_dataset(AQUADOPP_STAGE1)["pressure"].values


def _offsets(**kw):
    datasets, meta = offsets.load_mooring_instruments(
        "egM2_2018", None, file_suffix="_stage3", **kw
    )
    return [ds["time"].values for ds in datasets], meta["name"]


def _equal_arrays(a, b):
    assert len(a[0]) == len(b[0]) > 0 and a[1] == b[1]
    for x, y in zip(a[0], b[0], strict=True):
        np.testing.assert_array_equal(x, y)


#: (deprecation key, the old call, the new call, how the two results compare)
_KEYWORDS = [
    (
        "oceanarray.plotters.spectrum.draw_spectrum(lat=)",
        lambda: _spectrum(lat=LAT),
        lambda: _spectrum(latitude=LAT),
        None,
    ),
    (
        "oceanarray.plotters.spectrum.draw_grid_rotary_spectrum(lat=)",
        lambda: _texts(spectrum.draw_grid_rotary_spectrum(_grid(), lat=LAT)),
        lambda: _texts(spectrum.draw_grid_rotary_spectrum(_grid(), latitude=LAT)),
        None,
    ),
    (
        "oceanarray.inspect.variables(data=)",
        lambda: inspect.variables(data=_grid()).data,
        lambda: inspect.variables(ds=_grid()).data,
        pd.testing.assert_frame_equal,
    ),
    (
        "oceanarray.inspect.attributes(data=)",
        lambda: inspect.attributes(data=str(GRID)),
        lambda: inspect.attributes(str(GRID)),
        pd.testing.assert_frame_equal,
    ),
    (
        "oceanarray.pipeline.clock.offsets.split_value(data=)",
        lambda: offsets.split_value(data=_stage1_pressure()),
        lambda: offsets.split_value(values=_stage1_pressure()),
        None,
    ),
    (
        "oceanarray.analysis.spectral.select_levels(data=)",
        lambda: spectral.select_levels(
            data=_grid_temperature()[0], pressure=_grid_temperature()[1]
        ),
        lambda: spectral.select_levels(*_grid_temperature()),
        None,
    ),
    (
        "oceanarray.pipeline.gridders.filters.filter_sigma_tukey(data=)",
        lambda: filters.filter_sigma_tukey(
            data=_grid_temperature()[0], window_samples=25
        ),
        lambda: filters.filter_sigma_tukey(_grid_temperature()[0], 25),
        np.testing.assert_array_equal,
    ),
    (
        "oceanarray.plotters.primitives.pcolormesh_panel(data=)",
        lambda: _panel(data=_grid_temperature()[0]),
        lambda: _panel(values=_grid_temperature()[0]),
        np.testing.assert_array_equal,
    ),
    (
        "oceanarray.plotters.current.draw_rose_grid(serial_list=)",
        lambda: _roses(serial_list=list(xr.load_dataset(STACK)["serial"].values)),
        lambda: _roses(serials=list(xr.load_dataset(STACK)["serial"].values)),
        None,
    ),
    (
        "oceanarray.plotters.diagnostic.draw_windows(instr_type=)",
        lambda: _texts(diagnostic.draw_windows(MICROCAT, instr_type="microcat")),
        lambda: _texts(diagnostic.draw_windows(MICROCAT, "microcat")),
        None,
    ),
    (
        "oceanarray.plotters.current.progressive_vector(dt_s=)",
        lambda: _vector(dt_s=_velocities()[2]),
        lambda: _vector(dt_seconds=_velocities()[2]),
        _same_trajectories,
    ),
    (
        "oceanarray.readers.sbe.repair_sbe_ascii(file_path=)",
        lambda: sbe.repair_sbe_ascii(file_path=RAW_ASC).read_text(),
        lambda: sbe.repair_sbe_ascii(str(RAW_ASC)).read_text(),
        None,
    ),
    (
        "oceanarray.pipeline.raw_files.find_file_tag(filename=)",
        lambda: raw_files.find_file_tag(filename="rtwb1_01_2014_001.microcat"),
        lambda: raw_files.find_file_tag("rtwb1_01_2014_001.microcat"),
        None,
    ),
    (
        "oceanarray.pipeline.clock.offsets.load_mooring_instruments(output_path=)",
        lambda: _offsets(output_path=f"{PROC / 'egM2_concat'}/"),
        lambda: _offsets(proc_dir=f"{PROC / 'egM2_concat'}/"),
        _equal_arrays,
    ),
]


@pytest.mark.parametrize(
    ("key", "old", "new", "same"),
    _KEYWORDS,
    ids=lambda v: v if isinstance(v, str) else "",
)
def test_an_old_keyword_warns_once_and_gives_the_same_result(key, old, new, same):
    """The 0.6.2 keyword warns once, naming the new one and 0.8.0, and gives the new keyword's result."""
    before, after = _old_and_new(key, old, new)
    if same is None:
        assert before == after
        assert before is not None and (not isinstance(before, list) or before)
    else:
        same(before, after)
    assert "0.8.0" in _deprecated.message(key)


def test_find_file_tag_finds_the_rodb_tag():
    """The OSNAP RODB file carries the _001 tag."""
    assert raw_files.find_file_tag("rtwb1_01_2014_001.microcat") == "_001"


@pytest.mark.parametrize(
    ("key", "write"),
    [
        (
            "oceanarray.pipeline.gridders.rapid_interp.save_climatology(output_path=)",
            lambda path, **kw: rapid_interp.save_climatology(
                _grid(), **{kw["name"]: path}
            ),
        ),
        (
            "oceanarray.plotters.animation.animate_hodograph(output_path=)",
            lambda path, **kw: animation.animate_hodograph(
                xr.load_dataset(AQUADOPP), frame_hours=96.0, **{kw["name"]: path}
            ),
        ),
        (
            "oceanarray.plotters.draw_microcat_raw(save_path=)",
            lambda path, **kw: plt.close(
                plotters.draw_microcat_raw(
                    xr.load_dataset(MICROCAT), **{kw["name"]: path}
                )
            ),
        ),
        (
            "oceanarray.plotters.draw_aquadopp_raw(save_path=)",
            lambda path, **kw: plt.close(
                plotters.draw_aquadopp_raw(
                    xr.load_dataset(AQUADOPP), **{kw["name"]: path}
                )
            ),
        ),
        (
            "oceanarray.plotters.draw_mooring_timeseries(save_path=)",
            lambda path, **kw: plt.close(
                plotters.draw_mooring_timeseries(
                    PROC, "dune2_1_2026", show=False, **{kw["name"]: path}
                )
            ),
        ),
    ],
)
def test_an_old_output_keyword_warns_and_writes_the_same_file(tmp_path, key, write):
    """The old output keyword warns once and writes where out_path= writes."""
    old_keyword = key.partition("(")[2].rstrip("=)")
    suffix = {"save_climatology": ".nc", "animate_hodograph": ".gif"}.get(
        key.partition("(")[0].rsplit(".", 1)[1], ".png"
    )
    old, new = tmp_path / f"old{suffix}", tmp_path / f"new{suffix}"
    _old_and_new(
        key,
        lambda: write(old, name=old_keyword),
        lambda: write(new, name="out_path"),
    )
    assert old.exists() and new.exists()
    if suffix == ".nc":
        xr.testing.assert_equal(xr.load_dataset(old), xr.load_dataset(new))


def test_combine_mooring_pdf_output_path_warns_and_reads_the_same_folder(tmp_path):
    """combine_mooring_pdf(output_path=) warns, then reads the folder as out_path= does."""
    key = "oceanarray.reports.combine_mooring_pdf(output_path=)"
    with (
        pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))),
        pytest.raises(FileNotFoundError, match="dune2_1_2026") as old,
    ):
        combine_mooring_pdf(DUNE2, "dune2_1_2026", output_path=tmp_path / "old.pdf")
    with pytest.raises(FileNotFoundError) as new:
        combine_mooring_pdf(DUNE2, "dune2_1_2026", out_path=tmp_path / "new.pdf")
    assert str(old.value) == str(new.value)


def _entries(name: Path) -> list[dict]:
    return yaml.safe_load(name.read_text(encoding="utf-8"))["clamp"]


def test_hab_for_keeps_its_0_6_2_value_and_resolve_hab_gives_meters():
    """hab_for warns and returns the YAML's hab as 0.6.2 did; resolve_hab returns meters."""
    from oceanarray import instruments

    with pytest.warns(
        DeprecationWarning,
        match=re.escape(_deprecated.message("oceanarray.instruments.hab_for")),
    ):
        hab_for = instruments.hab_for
    dune2 = _entries(DUNE2_YAML)
    egm2 = _entries(PROC / "egM2_concat" / "egM2_2018" / "egM2_2018.mooring.yaml")
    # What 0.6.2 returned for these entries.
    assert [hab_for(e) for e in dune2] == [425, 226]
    assert all(type(hab_for(e)) is int for e in dune2)
    assert [hab_for(e) for e in egm2] == [936.0, 436.0, 51.0]
    assert [resolve_hab(e) for e in dune2] == [425.0, 226.0]
    assert all(type(resolve_hab(e)) is float for e in dune2 + egm2)


def test_format_latlon_and_format_ddm_keep_their_0_6_2_text():
    """The two old position formatters warn and give 0.6.2's text for dune2's position."""
    from oceanarray import location

    for name in ("format_latlon", "format_ddm"):
        with pytest.warns(
            DeprecationWarning,
            match=re.escape(_deprecated.message(f"oceanarray.location.{name}")),
        ):
            getattr(location, name)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        format_latlon, format_ddm = location.format_latlon, location.format_ddm
    # What 0.6.2 returned.
    assert format_latlon(LAT, LON) == ("65.7319° N", "27.8000° W")
    assert format_latlon(LAT, LON, ndp=2) == ("65.73° N", "27.80° W")
    assert format_ddm(LAT, is_lat=True) == "65° 43.91′ N"
    assert format_ddm(LON, is_lat=False) == "027° 48.00′ W"
    assert latitude_text(LAT, format="decimal") == format_latlon(LAT, LON)[0]
    assert longitude_text(LON) == format_ddm(LON, is_lat=False)


def test_primitives_colorbar_norm_keeps_its_data_keyword():
    """plotters.primitives.colorbar_norm takes data= as 0.6.2 did, giving 0.6.2's bounds."""
    values = _grid()["temperature"].values
    key = "oceanarray.plotters.primitives.colorbar_norm"
    with pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))):
        old = primitives.colorbar_norm
    bounds, _ = old(values)
    # 0.6.2: 30 bounds from 0.5 to 7.75; with n=10, 16 from 0.5 to 8.0.
    assert (len(bounds), bounds[0], bounds[-1]) == (30, 0.5, 7.75)
    bounds, _ = old(data=values, n=10)
    assert (len(bounds), bounds[0], bounds[-1]) == (16, 0.5, 8.0)
    np.testing.assert_array_equal(bounds, colorbars.colorbar_norm(values, n=10)[0])


def _nortek_csv(path: Path) -> Path:
    """Write the dune2 Aquadopp's stage-1 record in the AquaPro CSV layout."""
    ds = xr.load_dataset(AQUADOPP_STAGE1).isel(time=slice(0, 200))
    columns = {
        "dateTime": pd.to_datetime(ds["time"].values).strftime("%Y-%m-%d %H:%M:%S"),
        "Pressure": ds["pressure"].values,
        "Temperature": ds["temperature"].values,
        "Heading": ds["heading"].values,
        "Pitch": ds["pitch"].values,
        "Roll": ds["roll"].values,
        "serialNumber": 9920,
    }
    for i in (1, 2, 3):
        columns[f"velBeam{i}#1"] = ds[f"velocity_beam{i}"].values
    pd.DataFrame(columns).to_csv(path, sep=";", index=False)
    return path


def test_load_nortek_csv_warns_and_reads_as_read_nortek_csv(tmp_path):
    """load_nortek_csv(file_path=) at both 0.6.2 paths warns and gives read_nortek_csv's dataset."""
    from oceanarray import readers
    from oceanarray.readers import nortek

    csv = _nortek_csv(tmp_path / "Average Velocity DF3.csv")
    new = read_nortek_csv(csv)
    for module, key in (
        (readers, "oceanarray.readers.load_nortek_csv"),
        (nortek, "oceanarray.readers.nortek.load_nortek_csv"),
    ):
        with pytest.warns(
            DeprecationWarning, match=re.escape(_deprecated.message(key))
        ):
            load_nortek_csv = module.load_nortek_csv
        xr.testing.assert_identical(load_nortek_csv(file_path=csv), new)
    assert new.sizes["time"] == 200


@pytest.mark.parametrize(
    ("module", "old", "new", "argument"),
    [
        (logger, "format_rel_path", "rel_path_text", (MICROCAT, PROC)),
        (logger, "format_time", "time_text", (np.datetime64("2026-07-11T20:30:00.4"),)),
    ],
)
def test_old_logger_names_warn_and_give_the_new_text(module, old, new, argument):
    """format_rel_path and format_time warn once and are the *_text functions."""
    key = f"oceanarray.logger.{old}"
    with pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))):
        func = getattr(module, old)
    assert func is getattr(module, new)
    assert func(*argument) == getattr(module, new)(*argument)


def test_logger_texts_on_real_values():
    assert logger.rel_path_text(MICROCAT, PROC) == (
        "dune2_1_2026/microcat/dune2_1_2026_2941_stage3.nc"
    )
    assert logger.time_text(np.datetime64("2026-07-11T20:30:00.4")) == (
        "2026-07-11T20:30:00"
    )


def test_originator_dictionary_warns_and_translates_the_cf7_flags():
    """pipeline.qc.originator.dictionary warns and gives flag_translation of CF7's flags."""
    from oceanarray.pipeline.qc import originator

    key = "oceanarray.pipeline.qc.originator.dictionary"
    with pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))):
        dictionary = originator.dictionary
    flags = xr.load_dataset(CF7_MCTD)["TEMP_QC"]
    entries = originator_flags.flag_translation(flags)
    assert entries and dictionary(flags) == entries


@pytest.mark.parametrize("page", ["instruments", "stack", "grid"])
def test_old_report_page_flags_parse_and_warn(page):
    """report --instruments/--stack/--grid still parse, with a warning naming --pages."""
    with pytest.warns(DeprecationWarning, match=f"use --pages {page}"):
        args = build_parser().parse_args(["report", "dune2_1_2026", f"--{page}"])
    assert getattr(args, f"page_{page}") is True
    args = build_parser().parse_args(["report", "dune2_1_2026", "--pages", page])
    assert args.pages == [page]


def test_report_pages_rejects_an_unknown_page():
    """--pages accepts only instruments, stack and grid."""
    with pytest.raises(SystemExit):
        build_parser().parse_args(["report", "dune2_1_2026", "--pages", "stacks"])


def test_paths_from_root_puts_every_folder_under_the_root(tmp_path):
    assert oa.Paths.from_root(tmp_path).proc_dir == tmp_path / "proc"


def test_inspect_opens_a_pathlike():
    """inspect.variables and inspect.attributes open a pathlib.Path as they open a str."""
    stage1 = AQUADOPP_STAGE1
    assert inspect.variables(stage1).data.equals(inspect.variables(str(stage1)).data)
    assert inspect.attributes(stage1).equals(inspect.attributes(str(stage1)))


def test_load_mooring_instruments_takes_a_path():
    """proc_dir may be a Path, with or without a trailing separator."""
    _equal_arrays(
        _offsets(proc_dir=PROC / "egM2_concat"),
        _offsets(proc_dir=f"{PROC / 'egM2_concat'}/"),
    )
