"""Tests for oceanarray.config.parameters: the VARIABLES registry and its lookups."""

import re
from pathlib import Path

import pytest

from oceanarray.config import labels
from oceanarray.config import parameters as params


class TestVariablesRegistry:
    def test_variables_is_dict(self):
        assert isinstance(params.VARIABLES, dict)

    def test_all_entries_have_required_keys(self):
        required = {"label", "units", "standard_name", "cmap"}
        for var, entry in params.VARIABLES.items():
            missing = required - entry.keys()
            assert not missing, f"{var!r} missing keys: {missing}"

    def test_all_entries_have_label(self):
        for var, entry in params.VARIABLES.items():
            assert isinstance(entry["label"], str) and entry["label"], (
                f"{var!r} empty label"
            )

    def test_every_registered_variable_has_a_display_unit(self):
        """The registry unit, spelled for display, is never empty nor the label."""
        for var, entry in params.VARIABLES.items():
            u = labels.registry_unit(var)
            assert isinstance(u, str) and u, f"{var!r} empty unit"
            assert entry["label"] not in u, f"{var!r} unit {u!r} contains the label"

    def test_units_field_is_ascii(self):
        for var, entry in params.VARIABLES.items():
            u = entry["units"]
            assert isinstance(u, str), f"{var!r} units is not a str"
            assert u.isascii(), (
                f"{var!r} units {u!r} contains non-ASCII; use udunits-2 form"
            )

    def test_standard_name_is_str_or_none(self):
        for var, entry in params.VARIABLES.items():
            sn = entry["standard_name"]
            assert sn is None or isinstance(sn, str), (
                f"{var!r} standard_name wrong type"
            )

    def test_cmap_is_str_or_none(self):
        for var, entry in params.VARIABLES.items():
            cm = entry["cmap"]
            assert cm is None or isinstance(cm, str), f"{var!r} cmap wrong type"

    @pytest.mark.parametrize(
        "var",
        [
            "temperature",
            "salinity",
            "pressure",
            "depth",
            "conservative_temperature",
            "absolute_salinity",
            "east_velocity",
            "north_velocity",
            "up_velocity",
        ],
    )
    def test_core_variables_present(self, var):
        assert var in params.VARIABLES

    @pytest.mark.parametrize(
        "var,vmin,vmax",
        [
            ("temperature", -5.0, 42.0),
            ("conservative_temperature", -5.0, 42.0),
            ("conductivity", 0.0, 80.0),
            ("pressure", 0.0, 11000.0),
            ("depth", 0.0, 12000.0),
        ],
    )
    def test_os1_valid_range_populated(self, var, vmin, vmax):
        entry = params.VARIABLES[var]
        assert entry["valid_min"] == vmin, f"{var!r} valid_min mismatch"
        assert entry["valid_max"] == vmax, f"{var!r} valid_max mismatch"

    def test_cmaps_by_variable_excludes_none(self):
        assert all(v is not None for v in params.CMAPS_BY_VARIABLE.values())

    def test_cmaps_by_variable_subset_of_variables(self):
        assert params.CMAPS_BY_VARIABLE.keys() <= params.VARIABLES.keys()


class TestIsKnownInstrumentType:
    def test_known_lower_case_type(self):
        assert params.is_known_instrument_type("microcat")

    def test_adcp_matches_either_case(self):
        # The YAML spelling is upper-case; matching ignores case so neither warns.
        assert params.is_known_instrument_type("ADCP")
        assert params.is_known_instrument_type("adcp")

    def test_other_type_matches_regardless_of_case(self):
        assert params.is_known_instrument_type("AQUADOPP")

    def test_thermistor_is_known(self):
        # OSNAP WHOI/NIOZ thermistors, delivered as OceanSITES "MT" files.
        assert params.is_known_instrument_type("thermistor")
        assert params.INSTRUMENT_FILE_TYPES["thermistor"] == ["oceansites"]
        assert params.INSTRUMENT_FAMILIES["thermistor"] == "hydrography"

    def test_unknown_type_is_rejected(self):
        assert not params.is_known_instrument_type("xbt")


def test_valid_limits_only_where_a_physical_limit_is_known():
    """valid_min / valid_max are physical limits, never the QC gross range."""
    expected = {
        "temperature": (-5.0, 42.0),
        "conservative_temperature": (-5.0, 42.0),
        "potential_temperature": (-5.0, 42.0),
        "conductivity": (0.0, 80.0),
        "salinity": (0.0, 42.0),
        "pressure": (0.0, 11000.0),
        "depth": (0.0, 12000.0),
        "east_velocity": (-10.0, 10.0),
        "north_velocity": (-10.0, 10.0),
        "up_velocity": (-10.0, 10.0),
    }
    assert {
        v: (e["valid_min"], e["valid_max"])
        for v, e in params.VARIABLES.items()
        if "valid_min" in e
    } == expected


def test_docs_valid_range_table_matches_registry():
    """The physical-limits table on the auto-QC page lists the registry's limits."""
    page = Path(__file__).parents[2] / "docs" / "source" / "methods" / "auto_qc.rst"
    text = page.read_text(encoding="utf-8")
    table = text[text.index("**Physical limits**") :].split(".. list-table::")[1]
    table = table.split("\n\n**")[0]
    cells = re.findall(r"^\s+(?:\* )?- (.*)$", table, flags=re.MULTILINE)
    rows = [cells[i : i + 5] for i in range(5, len(cells), 5)]
    documented = {
        r[0].strip("`"): (
            float(r[1].replace("−", "-")),
            float(r[2].replace("−", "-")),
            r[3].strip("`"),
        )
        for r in rows
    }
    expected = {
        v: (e["valid_min"], e["valid_max"], e["units"])
        for v, e in params.VARIABLES.items()
        if "valid_min" in e
    }
    assert documented == expected
