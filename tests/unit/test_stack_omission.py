"""The stack builds a partial file when one instrument fails, and records it.

An instrument with unrecognised units (or an unreadable file) is dropped from the
stack rather than aborting it — partial stacks are operationally useful — but the
omission is recorded in an ``instruments_omitted`` global attribute.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import xarray as xr
import yaml

from oceanarray import mooring as _mooring
from oceanarray.exceptions import MooringError
from oceanarray.pipeline.read_mooring import read_mooring
from oceanarray.pipeline.stack import stack

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "proc" / "dune2_1_2026"


def _corrupt_units(nc_path: Path, var: str, bad_units: str) -> None:
    ds = xr.open_dataset(nc_path, engine="netcdf4", decode_timedelta=False).load()
    ds.close()
    ds[var].attrs["units"] = bad_units
    ds.to_netcdf(nc_path, engine="netcdf4")


def _stack(proc: Path) -> xr.Dataset:
    """Stack the stage-3 files of the mooring in *proc*."""
    cfg = _mooring.load(proc / "dune2_1_2026.mooring.yaml")
    return stack(read_mooring(cfg, stage=3, mooring_dir=proc), cfg)


def test_stack_without_deployment_window_raises(tmp_path):
    """A config load() accepts but with no deployment window fails loud, not KeyError."""
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    mooring_path = proc / "dune2_1_2026.mooring.yaml"
    cfg = yaml.safe_load(mooring_path.read_text())
    cfg.pop("deployment_time", None)
    cfg.pop("recovery_time", None)
    mooring_path.write_text(yaml.dump(cfg))
    with pytest.raises(MooringError, match="deployment_time"):
        _stack(proc)


def test_stack_omits_bad_units_instrument_but_builds_and_records(tmp_path):
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    # Give the microcat (serial 2941) an unrecognised temperature unit so the
    # units pass raises UnitsError when the stack loads it.
    _corrupt_units(
        proc / "microcat" / "dune2_1_2026_2941_stage3.nc", "temperature", "Kelvin"
    )

    ds = _stack(proc)
    omitted = ds.attrs.get("instruments_omitted", "")
    # The omitted instrument must leave NO phantom level: N_LEVELS and the recorded
    # omission agree (one of two instruments dropped -> exactly one level, 9920).
    assert ds.sizes["N_LEVELS"] == 1, f"phantom level: N_LEVELS={ds.sizes['N_LEVELS']}"
    assert "2941" not in [str(s) for s in ds["serial"].values], (
        "the omitted serial must not appear as a stack level"
    )
    assert "2941" in omitted, f"omitted instrument not recorded: {omitted!r}"
    assert "units error" in omitted.lower()


def test_stack_all_instruments_omitted_raises(tmp_path):
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    # Corrupt BOTH instruments so every one is omitted.
    _corrupt_units(
        proc / "microcat" / "dune2_1_2026_2941_stage3.nc", "temperature", "Kelvin"
    )
    _corrupt_units(
        proc / "aquadopp" / "dune2_1_2026_9920_stage3.nc", "temperature", "Kelvin"
    )

    with pytest.raises(MooringError):
        _stack(proc)


def _set_yaml_key(proc: Path, serial: int, key: str, value: object) -> None:
    import yaml

    path = proc / "dune2_1_2026.mooring.yaml"
    cfg = yaml.safe_load(path.read_text())
    for entry in cfg["clamp"]:
        if str(entry["serial"]).rstrip("*") == str(serial):
            entry[key] = value
    path.write_text(yaml.safe_dump(cfg, sort_keys=False))


def test_stack_false_excludes_and_records_without_failing(tmp_path):
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    _set_yaml_key(proc, 2941, "stack", False)
    ds = _stack(proc)
    assert ds.sizes["N_LEVELS"] == 1
    assert "2941" in ds.attrs["instruments_excluded"]
    assert "instruments_omitted" not in ds.attrs


def test_low_passed_file_without_stack_false_is_omitted(tmp_path):
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    nc = proc / "microcat" / "dune2_1_2026_2941_stage3.nc"
    ds = xr.open_dataset(nc, engine="netcdf4", decode_timedelta=False).load()
    ds.close()
    ds.attrs["originator_low_passed"] = "2-day low-pass, 12-hour time step"
    ds.to_netcdf(nc, engine="netcdf4")
    out = _stack(proc)
    assert "stack: false" in out.attrs["instruments_omitted"]


def test_stack_names_an_entry_with_no_hab():
    """A stacked entry with no hab is omitted and named, not silently dropped."""
    from oceanarray import mooring as _mooring
    from oceanarray.pipeline.read_mooring import read_mooring
    from oceanarray.pipeline.stack import stack

    cfg = _mooring.load(_FIXTURE / "dune2_1_2026.mooring.yaml")
    for entry in cfg["clamp"]:
        if str(entry["serial"]) == "2941":
            entry.pop("hab")
    datasets = read_mooring(cfg, stage=3, mooring_dir=_FIXTURE)
    ds = stack(datasets, cfg)
    omitted = ds.attrs["instruments_omitted"]
    assert "microcat s/n 2941 (no hab in the mooring YAML" in omitted
    assert [str(s) for s in ds["serial"].values] == ["9920"]


def test_stack_does_not_report_a_skipped_entry_with_no_hab():
    from oceanarray import mooring as _mooring
    from oceanarray.pipeline.read_mooring import read_mooring
    from oceanarray.pipeline.stack import stack

    cfg = _mooring.load(_FIXTURE / "dune2_1_2026.mooring.yaml")
    datasets = read_mooring(cfg, stage=3, serials=["9920"], mooring_dir=_FIXTURE)
    for entry in cfg["clamp"]:
        if str(entry["serial"]) == "2941":
            entry.pop("hab")
            entry["skip"] = True
    ds = stack(datasets, cfg)
    assert "instruments_omitted" not in ds.attrs


def test_stack_names_a_one_sample_instrument_as_slower_than_step(tmp_path):
    """An instrument cut to one sample is listed in instruments_slower_than_step."""
    shutil.copytree(_FIXTURE, tmp_path / "dune2_1_2026")
    proc = tmp_path / "dune2_1_2026"
    nc = proc / "microcat" / "dune2_1_2026_2941_stage3.nc"
    ds = xr.open_dataset(nc, engine="netcdf4", decode_timedelta=False).load()
    ds.close()
    mid = ds.sizes["time"] // 2
    ds.isel(time=slice(mid, mid + 1)).to_netcdf(nc, engine="netcdf4")

    out = _stack(proc)
    assert "s/n 2941 (1 sample)" in out.attrs["instruments_slower_than_step"]
