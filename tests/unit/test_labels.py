"""Tests for oceanarray.config.labels: label text from the registry and the data."""

import re
from pathlib import Path

import matplotlib.pyplot as plt
import pytest
import xarray as xr

from oceanarray import _deprecated
from oceanarray.config import labels, unit_tables
from oceanarray.config import parameters as params
from oceanarray.config.unit_tables import unit_label

_PROC = Path(__file__).resolve().parents[1] / "fixtures" / "proc"
#: A stage file oceanarray wrote, and a record imported from OSNAP OceanSITES.
_STAGE1 = _PROC / "dune2_1_2026" / "aquadopp" / "dune2_1_2026_9920_stage1.nc"
_STAGE3 = _PROC / "dune2_1_2026" / "aquadopp" / "dune2_1_2026_9920_stage3.nc"
_GRID = _PROC / "dune2_1_2026" / "dune2_1_2026_grid.nc"
_MICROCAT = _PROC / "dune2_1_2026" / "microcat" / "dune2_1_2026_2941_stage3.nc"
_IMPORTED = (
    _PROC / "egM2_concat" / "egM2_2016" / "currentmeter" / "egM2_2016_8364_stage3.nc"
)


def _open(path: Path) -> xr.Dataset:
    """Return a committed file, loaded."""
    with xr.open_dataset(path) as ds:
        return ds.load()


def _vlabel_0_6_2(var: str) -> str:
    """Return the label 0.6.2's ``vlabel`` gave: registry name and registry unit."""
    return f"{params.VARIABLES[var]['label']} ({_vunit_0_6_2(var) or '1'})"


def _vunit_0_6_2(var: str) -> str:
    """Return the unit 0.6.2's ``vunit`` gave: the registry unit, spelled."""
    entry = params.VARIABLES[var]
    return unit_label(entry["units"], entry["standard_name"])


class TestLabelText:
    def test_prefix_applies_to_the_name_not_the_unit(self):
        ds = _open(_STAGE1)
        assert labels.label_text(ds, "temperature", prefix="Δ") == "ΔTemperature (°C)"

    @pytest.mark.parametrize("path", [_STAGE1, _IMPORTED])
    def test_our_files_keep_the_registry_label(self, path):
        """On files oceanarray wrote, every registered variable reads as before."""
        ds = _open(path)
        assert {"temperature", "pressure", "pitch"} <= set(ds.data_vars)
        for var in params.VARIABLES:
            assert labels.label_text(ds, var) == _vlabel_0_6_2(var), var

    def test_the_unit_comes_from_the_data(self):
        """An imported record in cm/s and kPa is labelled in cm/s and kPa."""
        ds = _open(_IMPORTED)
        ds["east_velocity"].attrs["units"] = "cm s-1"
        ds["pressure"].attrs["units"] = "kPa"
        assert labels.label_text(ds, "east_velocity") == "Eastward velocity (cm/s)"
        assert labels.variable_unit_text(ds, "pressure") == "kPa"
        assert labels.label_text(ds, "north_velocity") == "Northward velocity (m/s)"

    @pytest.mark.parametrize("units", ["cm/s", "furlong"])
    def test_a_registered_variable_keeps_its_name_whatever_its_unit(self, units):
        """A unit the tables cannot spell passes through; the name stays."""
        ds = _open(_IMPORTED)
        ds["east_velocity"].attrs["units"] = units
        assert "long_name" in ds["east_velocity"].attrs
        assert labels.label_text(ds, "east_velocity") == f"Eastward velocity ({units})"

    def test_a_variable_without_units_gets_the_registry_unit(self):
        ds = _open(_IMPORTED)
        del ds["temperature"].attrs["units"]
        assert labels.label_text(ds, "temperature") == "Temperature (°C)"

    @pytest.mark.parametrize("var", ["battery_voltage", "speed_of_sound", "amplitude"])
    def test_an_unregistered_variable_shows_its_long_name(self, var):
        ds = _open(_STAGE1)
        attrs = ds[var].attrs
        assert var not in params.VARIABLES
        unit = unit_label(attrs["units"])
        assert labels.label_text(ds, var) == f"{attrs['long_name']} ({unit})"

    def test_an_unregistered_variable_without_units_is_its_name_alone(self):
        ds = _open(_STAGE3).rename(east_velocity="ue")
        del ds["ue"].attrs["units"], ds["ue"].attrs["long_name"]
        assert labels.label_text(ds, "ue") == "ue"
        assert labels.variable_unit_text(ds, "ue") == ""

    def test_practical_salinity_in_1_reads_psu(self):
        ds = _open(_MICROCAT)
        assert ds["salinity"].attrs["units"] == "1"
        assert labels.label_text(ds, "salinity") == "Salinity (PSU)"

    @pytest.mark.parametrize("units", ["FTU", "mg/L"])
    def test_turbidity_keeps_the_unit_of_its_data(self, units):
        """A Seapoint turbidity in FTU is not relabelled with the registry's NTU."""
        ds = _open(_MICROCAT)
        ds["turbidity"] = ds["temperature"].copy(data=ds["temperature"].values * 0)
        ds["turbidity"].attrs = {"units": units, "standard_name": "sea_water_turbidity"}
        assert labels.label_text(ds, "turbidity") == f"Turbidity ({units})"
        ds["turbidity"].attrs["units"] = "1"
        assert labels.label_text(ds, "turbidity") == "Turbidity (NTU)"

    def test_a_bare_dimensionless_unit_is_the_name_alone(self):
        ds = _open(_MICROCAT).rename(salinity="sp")
        del ds["sp"].attrs["standard_name"]
        assert labels.label_text(ds, "sp") == "Practical Salinity"
        assert labels.variable_unit_text(ds, "sp") == ""

    def test_sigma0_is_labelled_in_its_own_unit(self):
        grid = _open(_GRID)
        assert labels.label_text(grid, "sigma0") == "σ₀ (kg/m³)"
        grid["sigma0"].attrs["units"] = "g m-3"
        assert labels.label_text(grid, "sigma0") == f"σ₀ ({unit_label('g m-3')})"

    def test_a_data_array_is_read_through_its_coordinates(self):
        grid = _open(_GRID)
        assert labels.variable_unit_text(grid["temperature"], "pressure") == "dbar"


class TestRegistryText:
    @pytest.mark.parametrize("var", sorted(params.VARIABLES))
    def test_registry_label_is_the_old_vlabel(self, var):
        assert labels.registry_label(var) == _vlabel_0_6_2(var)
        assert labels.registry_unit(var) == _vunit_0_6_2(var)

    def test_an_unregistered_variable_is_its_name(self):
        assert labels.registry_label("foo", prefix="My ") == "My foo"
        assert labels.registry_unit("foo") == ""

    def test_variable_unit_text_is_the_old_vunit_on_our_files(self):
        ds = _open(_STAGE1)
        for var in params.VARIABLES:
            assert labels.variable_unit_text(ds, var) == _vunit_0_6_2(var), var


@pytest.mark.parametrize(
    ("old", "call", "expected"),
    [
        (
            "config.parameters.vlabel",
            lambda: params.vlabel("pressure", prefix="Gridded "),
            "Gridded Pressure (dbar)",
        ),
        ("config.parameters.vunit", lambda: params.vunit("salinity"), "PSU"),
        (
            "config.parameters.vlabel",
            lambda: params.vlabel("nonexistent_variable"),
            "nonexistent_variable",
        ),
        (
            "config.unit_tables.var_unit_label",
            lambda: unit_tables.var_unit_label(_open(_STAGE1)["temperature"]),
            "°C",
        ),
    ],
)
def test_the_old_label_helpers_warn_and_give_their_old_text(old, call, expected):
    key = f"oceanarray.{old}"
    with pytest.warns(DeprecationWarning, match=re.escape(_deprecated.message(key))):
        assert call() == expected


def test_a_hodograph_of_unregistered_velocities_without_units_has_no_brackets():
    from oceanarray.plotters import current

    ds = _open(_STAGE3)
    ds = ds.rename(east_velocity="ue", north_velocity="vn")
    for var in ("ue", "vn"):
        del ds[var].attrs["units"]
    fig = current.draw_hodograph(ds, u_var="ue", v_var="vn")
    labels = {ax.get_xlabel() for ax in fig.axes} | {ax.get_ylabel() for ax in fig.axes}
    assert {"East", "North"} <= labels
    assert not any("()" in label for label in labels)
    plt.close(fig)


def test_vlabel_keeps_its_positional_prefix():
    with pytest.warns(DeprecationWarning):
        old = params.vlabel("temperature", "Δ")
    assert old == labels.registry_label("temperature", prefix="Δ")


def test_the_vlabel_warning_gives_prefix_as_a_keyword():
    """``prefix`` is keyword-only in ``registry_label``; the message says so."""
    text = _deprecated.message("oceanarray.config.parameters.vlabel")
    assert "registry_label(var, prefix=" in text and "label_text(ds, var)" in text
