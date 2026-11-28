"""Stage 1: raw instrument data → CF-NetCDF, faithful to the raw values.

:func:`stage1` takes raw datasets as :func:`~oceanarray.pipeline.read_mooring.read_mooring`
returns them (``stage=None``) and applies stage 1's transforms; it reads and writes no
files. :class:`MooringProcessor` reads each instrument's raw file, calls
:func:`stage1`, and writes ``<name>_<serial>_stage1.nc``.
"""

import logging
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr

from oceanarray import _deprecated, logger, paths
from oceanarray import mooring as _mooring
from oceanarray.config import parameters as params
from oceanarray.config.unit_tables import UnitsError
from oceanarray.exceptions import MooringError, StageError
from oceanarray.history import append_history
from oceanarray.logger import StageLog
from oceanarray.mooring import catalog
from oceanarray.mooring.instruments import (
    extract_inline_instruments,
    instrument_entries,
)
from oceanarray.mooring.location import parse_coordinate
from oceanarray.mooring.validation import check_depth_key
from oceanarray.paths import safe_serial, should_skip_regeneration
from oceanarray.pipeline import _attribution as attribution
from oceanarray.pipeline import _stage, sensors
from oceanarray.pipeline.raw_files import read_raw_file, resolve_raw_file
from oceanarray.pipeline.read_mooring import _join_raw, header_attrs
from oceanarray.pipeline.units import to_canonical_units
from oceanarray.writers import write
from oceanarray.writers.netcdf import as_stored

# Suppress noisy INFO/WARNING messages from seasenselib/pycnv.
logging.getLogger("seasenselib").setLevel(logging.WARNING)
logging.getLogger("seasenselib.pipeline.derivation").setLevel(logging.ERROR)
logging.getLogger("pycnv").setLevel(logging.WARNING)

log = logging.getLogger(__name__)


# Re-export for backward compatibility; canonical definition is in parameters.py.
ADCP_BIN_DIM: str = params.ADCP_BIN_DIM

# Variables and coordinates removed for specific file types.
VARS_TO_REMOVE = {
    "sbe-cnv": ["potential_temperature", "julian_days_offset", "density"],
    "sbe-ascii": ["potential_temperature", "julian_days_offset", "density"],
}
COORDS_TO_REMOVE = {
    "sbe-cnv": ["depth", "latitude", "longitude"],
    "sbe-ascii": ["depth", "latitude", "longitude"],
}

_NORTEK_TYPES = ("nortek-raw", "nortek-ascii", "nortek-csv")


def _file_serial(ds: xr.Dataset) -> str:
    """Return the serial an imported file states for its sensor, or ``""``."""
    for var in ds.data_vars.values():
        if value := var.attrs.get("originator_sensor_serial_number"):
            return str(value)
    return ""


def _rename_conductivity(dataset: xr.Dataset) -> xr.Dataset:
    """Rename the raw SBE CNV conductivity column to ``conductivity``."""
    # The raw names encode the unit and are NetCDF-illegal; only the name changes
    # here, the unit going to ``units``. The S/m -> mS cm-1 (x10) conversion is left
    # to to_canonical_units, the one place units are normalized.
    for raw_name, raw_units in (("cond0S/m", "S/m"), ("cond0mS/cm", "mS/cm")):
        if raw_name in dataset:
            data = dataset[raw_name]
            data.attrs["units"] = raw_units
            dataset = dataset.drop_vars(raw_name)
            dataset["conductivity"] = data
            break
    return dataset


# Known SBE CNV variable names containing '/' and their CF-compatible replacements.
# Keys that are already handled by _rename_conductivity are excluded.
# SBE's ``Mm/Kg`` suffix is *micro*moles per kg (umol kg-1), not millimoles — so
# the ``Mm/Kg`` columns map to the per-mass ``dissolved_oxygen`` (canonical
# umol kg-1) with no scaling, and the ``ML/L`` columns (mL/L, per volume) map to
# the separate ``dissolved_oxygen_ml_l`` family (canonical mL L-1); routing mL/L
# onto the per-mass variable would mix bases.  Verify the column meanings against
# the SBE Data Processing manual before merge.
_CNV_SLASH_RENAMES: dict[str, str] = {
    "sbeopoxMm/Kg": "dissolved_oxygen",  # SBE63 optode O2, umol/kg
    "sbeox0Mm/Kg": "dissolved_oxygen",  # SBE43 electrochemical O2, umol/kg
    "sbeox0ML/L": "dissolved_oxygen_ml_l",  # SBE43 electrochemical O2, mL/L
    "sbeox1Mm/Kg": "dissolved_oxygen_2",
    "sbeox1ML/L": "dissolved_oxygen_ml_l_2",
    "oxsatMm/Kg": "oxygen_saturation",
    "oxsatML/L": "oxygen_saturation",
}


def _rename_slash_vars(dataset: xr.Dataset) -> xr.Dataset:
    """Rename known SBE slash-named variables and warn about any remaining ones."""
    rename_map: dict[str, str] = {}
    for old, new in _CNV_SLASH_RENAMES.items():
        if old in dataset.data_vars:
            # Avoid clobbering a variable that already exists with the target name
            target = new
            if target in dataset.data_vars:
                target = f"{new}_raw"
            rename_map[old] = target

    if rename_map:
        dataset = dataset.rename_vars(rename_map)

    # Fallback: any remaining vars with '/' are not safe for NetCDF — replace with '_per_'
    remaining = [v for v in dataset.data_vars if "/" in v]
    if remaining:
        fallback = {v: v.replace("/", "_per_") for v in remaining}
        log.warning(
            f"Unrecognised variable name(s) containing '/': "
            f"{', '.join(remaining)} — sanitising to: "
            f"{', '.join(fallback.values())}"
        )
        dataset = dataset.rename_vars(fallback)

    return dataset


def _rename_sensor_vars(
    dataset: xr.Dataset, instrument_config: dict[str, Any]
) -> xr.Dataset:
    """Rename SENSOR_PRES_{sensor_serial} to SENSOR_PRES_{instrument_serial}."""
    # seasenselib names it after the pressure sensor's own serial (e.g. 2075203, not
    # the instrument's 7507); rename so all SENSOR_* variables share one suffix.
    instr_serial = safe_serial(instrument_config.get("serial", ""))
    if not instr_serial:
        return dataset
    expected = f"SENSOR_PRES_{instr_serial}"
    to_rename = {
        v: expected
        for v in list(dataset.data_vars)
        if v.startswith("SENSOR_PRES_") and v != expected
    }
    if to_rename:
        dataset = dataset.rename_vars(to_rename)
    return dataset


def _apply_units_override(
    dataset: xr.Dataset, instrument_config: dict[str, Any]
) -> xr.Dataset:
    """Replace a variable's units attribute with the one given in the mooring YAML."""
    # For a file whose units attribute is known to be wrong (e.g. conductivity
    # labelled S/m with values in mS/cm). Each entry is a units string, or a mapping
    # {units, reason} whose free-text reason is carried into the variable's attributes.
    overrides = instrument_config.get("units_override") or {}
    who = (
        f"{instrument_config.get('instrument', 'unknown')} s/n "
        f"{safe_serial(instrument_config.get('serial', 'unknown'))}"
    )
    for var, given in overrides.items():
        if var not in dataset.data_vars:
            raise MooringError(
                f"{who}: units_override names {var!r}, which the file does not hold "
                f"(variables: {sorted(dataset.data_vars)}); correct the variable "
                "name in the mooring YAML"
            )
        units, reason = _override_units_and_reason(who, var, given)
        attrs = dict(dataset[var].attrs)
        # Keep the stated value so the correction is visible in the output.
        attrs["units_override_from"] = str(attrs.get("units", ""))
        attrs["units"] = units
        if reason:
            attrs["units_override_reason"] = reason
        dataset[var].attrs = attrs
        log.info(
            f"  {var}: units overridden {attrs['units_override_from']!r} -> "
            f"{units!r} (mooring YAML units_override)"
            + (f": {reason}" if reason else "")
        )
    return dataset


def _override_units_and_reason(who: str, var: str, given: Any) -> tuple[str, str]:
    """Return the units and the reason (``""`` when none) of one override entry."""
    if isinstance(given, dict):
        unknown = sorted(set(given) - {"units", "reason"})
        if unknown or not given.get("units"):
            raise MooringError(
                f"{who}: units_override.{var} must be a units string or "
                f"{{units: <units>, reason: <text>}}; got {given!r}"
            )
        return str(given["units"]).strip(), str(given.get("reason") or "").strip()
    return str(given).strip(), ""


def _refuse_out_of_range(dataset: xr.Dataset, stated_units: dict[str, Any]) -> None:
    """Refuse a variable whose values contradict its units."""
    # Runs after the units pass; *stated_units* are the attributes from before it.
    for var in dataset.data_vars:
        entry = params.VARIABLES.get(var, {})
        lo, hi = entry.get("valid_min"), entry.get("valid_max")
        if lo is None or hi is None:
            continue
        values = np.asarray(dataset[var].values, dtype=float)
        if not np.isfinite(values).any():
            continue
        median = float(np.nanmedian(values))
        # A median outside the valid range means the stated units are wrong (a file
        # that says S/m but holds mS/cm becomes ten times too large).
        if not lo <= median <= hi:
            raise UnitsError(
                f"{var!r}: median {median:g} {dataset[var].attrs.get('units')} is "
                f"outside the valid range [{lo:g}, {hi:g}]; the file's units "
                f"{stated_units.get(var)!r} look wrong. Set units_override: "
                f"{{{var}: <units>}} on this instrument in the mooring YAML."
            )


def _drop_file_type_variables(dataset: xr.Dataset, file_type: str) -> xr.Dataset:
    """Remove unwanted variables and coordinates for specific file types."""
    # Remove variables
    vars_to_remove = VARS_TO_REMOVE.get(file_type, [])
    for var in vars_to_remove:
        if var in dataset.variables:
            log.debug(f"Removing variable: {var}")
            dataset = dataset.drop_vars(var)

    # Remove coordinates
    coords_to_remove = COORDS_TO_REMOVE.get(file_type, [])
    for coord in coords_to_remove:
        if coord in dataset.coords:
            log.debug(f"Removing coordinate: {coord}")
            dataset = dataset.drop_vars(coord)

    return dataset


def _add_global_attributes(
    dataset: xr.Dataset, mooring_dict: dict[str, Any]
) -> xr.Dataset:
    """Set the mooring YAML's name, position, water depth and deployment window.

    They replace any an imported file carries. Positions are decimal degrees, the
    deployment and seabed positions only when the mooring YAML gives them.
    """
    header = header_attrs(mooring_dict, warn=False)
    for key in _HEADER_ATTRS:
        if key in header:
            dataset.attrs[key] = header[key]
    for key in (
        "deployment_latitude",
        "deployment_longitude",
        "seabed_latitude",
        "seabed_longitude",
    ):
        value = parse_coordinate(mooring_dict.get(key))
        if value is not None:
            dataset.attrs[key] = value
    return dataset


#: The mooring YAML's header attributes stage 1 writes over an imported file's own.
_HEADER_ATTRS = (
    "mooring_name",
    "waterdepth",
    "latitude",
    "longitude",
    "deployment_time",
    "recovery_time",
)


def _add_sources(dataset: xr.Dataset, mooring_dict: dict[str, Any]) -> xr.Dataset:
    """Copy each ``<field>_source`` of the mooring YAML beside its field, with a history line.

    Provenance only: the field's value is the mooring YAML's, as without it.
    """
    for field in _mooring.SOURCE_FIELDS:
        source = mooring_dict.get(f"{field}_source")
        if not source:
            continue
        dataset.attrs[f"{field}_source"] = str(source)
        value = mooring_dict.get(field, "")
        unit = " m" if field == "waterdepth" else ""
        append_history(
            dataset, f"{field} {value}{unit} from the mooring YAML: {source}"
        )
    return dataset


def _add_instrument_metadata(
    dataset: xr.Dataset,
    instrument_config: dict[str, Any],
    mooring_dict: dict[str, Any],
) -> xr.Dataset:
    """Add the instrument's identity and record window scalars."""
    # No clock_offset here: stage 2 applies it and writes it, only when nonzero.
    dataset = dataset.assign(
        _stage.identity_variables(instrument_config, mooring_dict.get("waterdepth"))
    )
    dataset["instrument"] = instrument_config.get("instrument", "Unknown")
    dataset["start_time"] = instrument_config.get(
        "start_time", dataset.attrs["deployment_time"]
    )
    dataset["end_time"] = instrument_config.get(
        "end_time", dataset.attrs["recovery_time"]
    )
    return dataset


def _to_canonical_rdi(  # noqa: C901
    dataset: xr.Dataset,
    instrument_config: dict[str, Any],
) -> xr.Dataset:
    """Normalize the dataset produced by the ``rdi-raw`` seasenselib reader."""
    # Faithful to the raw data: no values are modified or removed. Pressure overflow
    # and other sensor artefacts are kept as-is; flagging is deferred to stage 3.
    import json

    # 1. Rename the spatial bin dimension: range → N_BINS
    #    (the range coordinate, meters above transducer, is kept under the new name)
    if "range" in dataset.dims:
        dataset = dataset.rename_dims({"range": ADCP_BIN_DIM})

    # 2. Split vel(dir, N_BINS, time) into named components (time, N_BINS).
    #    vel is already Earth frame (coord_sys=earth in the RDI setup), but
    #    magnetic_var_deg=0.0 is common, i.e. no declination applied: stage 3 does it.
    _DIR_MAP = {
        "E": (
            "east_velocity",
            "East velocity (magnetic ENU; declination correction not applied)",
        ),
        "N": (
            "north_velocity",
            "North velocity (magnetic ENU; declination correction not applied)",
        ),
        "U": ("up_velocity", "Up velocity"),
        "err": ("error_velocity", "Error velocity"),
    }
    _enu_extracted: list[str] = []
    if "vel" in dataset.data_vars:
        vel = dataset["vel"]
        for dir_label, (var_name, long_name) in _DIR_MAP.items():
            if dir_label in vel.dir.values:
                component = vel.sel(dir=dir_label).transpose("time", ADCP_BIN_DIM)
                component.attrs.update({"units": "m s-1", "long_name": long_name})
                dataset[var_name] = component
                _enu_extracted.append(var_name)
        dataset = dataset.drop_vars("vel")
        if "dir" in dataset.coords:
            dataset = dataset.drop_vars("dir")

    # 3. Rename dolfyn quality variable names to oceanarray standard names,
    #    transpose to (time, N_BINS, beam), and set long_name.
    _QUAL_RENAME: dict[str, tuple[str, str]] = {
        "amp": ("amplitude", "Acoustic signal amplitude"),
        "corr": ("correlation", "Acoustic signal correlation"),
        "prcnt_gd": ("percent_good", "Percent good"),
    }
    for dolfyn_name, (std_name, long_name) in _QUAL_RENAME.items():
        if dolfyn_name in dataset.data_vars:
            da = dataset[dolfyn_name].transpose("time", ADCP_BIN_DIM, "beam")
            da.attrs.setdefault("long_name", long_name)
            dataset[std_name] = da
            dataset = dataset.drop_vars(dolfyn_name)

    # Rename c_sound → speed_of_sound (matches Aquadopp convention)
    if "c_sound" in dataset.data_vars:
        dataset = dataset.rename_vars({"c_sound": "speed_of_sound"})

    # 4. Store beam2inst rotation matrix as global attrs; drop variable + dim coords
    if "beam2inst_orientmat" in dataset.data_vars:
        mat = dataset["beam2inst_orientmat"].values
        for _i in range(mat.shape[0]):
            for _j in range(mat.shape[1]):
                dataset.attrs[f"beam2inst_M{_i + 1}{_j + 1}"] = float(mat[_i, _j])
        dataset = dataset.drop_vars("beam2inst_orientmat")
        for _dim_coord in ("x1", "x2"):
            if _dim_coord in dataset.coords:
                dataset = dataset.drop_vars(_dim_coord)

    # 5. Transpose orientmat to (time, earth, inst)
    if "orientmat" in dataset.data_vars:
        dataset["orientmat"] = dataset["orientmat"].transpose("time", "earth", "inst")

    # 6. Extract instrument metadata from the raw_metadata JSON blob
    try:
        _raw_meta = json.loads(dataset.attrs.get("raw_metadata", "{}"))
        _ga = _raw_meta.get("blocks", {}).get("other", {}).get("global_attributes", {})
        for _raw_key, _attr_name in [
            ("cell_size", "cell_size_m"),
            ("blank_dist", "blanking_distance_m"),
            ("beam_angle", "beam_angle_deg"),
            ("n_cells", "n_cells"),
            ("pings_per_ensemble", "n_pings_per_ensemble"),
            ("carrier_freq", "carrier_freq_khz"),
            # Recording-time coordinate frame and tilt bin-mapping (RDI EX command).
            # The Stage-3 ADCP bin-pressure tilt correction reads these: earth + bin
            # mapping means the firmware already tilt-placed the bins, so it must NOT
            # apply cos(tilt) again (see compute_adcp_bin_pressure).
            ("coord_sys", "firmware_coordinate_system"),
            ("bin_mapping", "firmware_bin_mapping"),
        ]:
            if _raw_key in _ga:
                dataset.attrs[_attr_name] = _ga[_raw_key]
        _mag_var = _ga.get("magnetic_var_deg")
        if _mag_var is not None:
            dataset.attrs["instrument_magnetic_variation_deg"] = float(_mag_var)
        _orient_raw = _ga.get("orientation")
        if _orient_raw:
            dataset.attrs["orientation_instrument"] = str(_orient_raw)
    except (ValueError, TypeError, AttributeError) as e:  # raw_metadata malformed
        log.warning(
            "raw_metadata could not be read (%s); the ADCP setup attributes "
            "(cell size, firmware coordinate system, ...) are not copied",
            e,
        )

    # 7. Set coordinate system — only mark ENU if at least one ENU component was
    #    extracted.  If the RDI was configured in beam or instrument coords dolfyn
    #    uses different dir labels and _DIR_MAP matches nothing; calling the result
    #    "ENU" would be wrong and would confuse stage3.
    if _enu_extracted:
        dataset.attrs["coordinate_system"] = "ENU"
    else:
        dataset.attrs["coordinate_system"] = "UNK"
        log.warning(
            f"  _to_canonical_rdi extracted no ENU velocity components "
            f"for {instrument_config.get('serial', 'UNKNOWN')}.  "
            f"The RDI file may use beam or instrument coordinates rather than "
            f"earth frame.  'coordinate_system' set to 'UNK'; stage3 will not "
            f"apply beam→ENU rotation.  Re-process after converting to earth frame."
        )

    return dataset


def _set_adcp_orientation(
    dataset: xr.Dataset, entry: dict[str, Any], file_type: str
) -> xr.Dataset:
    """Set ``orientation_yaml`` from the entry; an ADCP without one is refused.

    The file's own orientation (``orientation_instrument``) is a cross-check: an
    imported file that disagrees is refused; an RDI header that disagrees is logged
    and the YAML orientation is used (the header switch can be wrong).
    """
    serial = entry.get("serial", "?")
    yaml_o = str(entry.get("orientation", "")).lower()
    if yaml_o not in ("up", "down"):
        raise MooringError(
            f"ADCP s/n {serial}: orientation {entry.get('orientation')!r} in the "
            "mooring YAML is not 'up' or 'down'; it is never assumed"
        )
    dataset.attrs["orientation_yaml"] = yaml_o
    dataset.attrs["orientation_source"] = "yaml"
    file_o = str(dataset.attrs.get("orientation_instrument", "")).lower()
    if file_o and file_o != yaml_o:
        msg = f"ADCP s/n {serial}: the file says '{file_o}', the YAML says '{yaml_o}'"
        if file_type in ("oceansites", "rodb"):
            raise MooringError(msg)
        log.warning(f"  {msg}; the YAML orientation is used")
    return dataset


def _set_adcp_beam_angle(dataset: xr.Dataset, entry: dict[str, Any]) -> xr.Dataset:
    """Set ``beam_angle_deg`` from the entry when the file gives none; the file's value wins.

    ``beam_angle_source`` records where it came from (``"instrument"`` or ``"yaml"``).
    """
    yaml_angle = entry.get("beam_angle_deg")
    file_angle = dataset.attrs.get("beam_angle_deg")
    if file_angle is not None:
        dataset.attrs["beam_angle_source"] = "instrument"
        if yaml_angle is not None and float(yaml_angle) != float(file_angle):
            log.warning(
                f"  ADCP s/n {entry.get('serial', '?')}: the file says beam angle "
                f"{float(file_angle):g} deg, the YAML says {float(yaml_angle):g}; "
                "the file's is used"
            )
    elif yaml_angle is not None:
        dataset.attrs["beam_angle_deg"] = float(yaml_angle)
        dataset.attrs["beam_angle_source"] = "yaml"
    return dataset


def _apply_nortek_xyz(dataset: xr.Dataset) -> xr.Dataset:
    """Rotate Nortek BEAM velocities to instrument XYZ with the header's T matrix."""
    keys = [f"nortek_T_M{r}{c}" for r in range(1, 4) for c in range(1, 4)]
    if not all(k in dataset.attrs for k in keys):
        return dataset
    if dataset.attrs.get("coordinate_system") != "BEAM":
        return dataset
    if "velocity_beam1" not in dataset.data_vars:
        return dataset
    t_matrix = np.array(
        [
            [dataset.attrs[f"nortek_T_M{r}{c}"] for c in range(1, 4)]
            for r in range(1, 4)
        ],
        dtype=float,
    )
    if dataset.attrs.get("nortek_pointing_down") == "True":
        t_matrix[1, :] = -t_matrix[1, :]
        t_matrix[2, :] = -t_matrix[2, :]
    b1 = dataset["velocity_beam1"].values.astype(float)
    b2 = dataset["velocity_beam2"].values.astype(float)
    b3 = dataset["velocity_beam3"].values.astype(float)
    valid = np.isfinite(b1) & np.isfinite(b2) & np.isfinite(b3)
    vx = np.full_like(b1, np.nan)
    vy = np.full_like(b1, np.nan)
    vz = np.full_like(b1, np.nan)
    if valid.any():
        xyz = t_matrix @ np.stack([b1[valid], b2[valid], b3[valid]])
        vx[valid], vy[valid], vz[valid] = xyz[0], xyz[1], xyz[2]
    tdim = dataset["velocity_beam1"].dims[0]
    vel_attrs = {"units": "m s-1"}
    dataset["velocity_x"] = xr.Variable(
        tdim, vx, {**vel_attrs, "long_name": "X velocity (instrument XYZ frame)"}
    )
    dataset["velocity_y"] = xr.Variable(
        tdim, vy, {**vel_attrs, "long_name": "Y velocity (instrument XYZ frame)"}
    )
    dataset["velocity_z"] = xr.Variable(
        tdim, vz, {**vel_attrs, "long_name": "Z velocity (instrument XYZ frame)"}
    )
    # Beam velocities are kept for verification; stage 3 then skips BEAM->XYZ.
    dataset.attrs["coordinate_system"] = "XYZ"
    return dataset


def _apply_analog_and_unit_hygiene(
    dataset: xr.Dataset, entry: dict[str, Any]
) -> xr.Dataset:
    """Label analog channels from the entry, drop placeholder units, and drop duplicate attrs."""
    # Enrich analog channel attributes from YAML analog_input_N / analog_input_N_units keys.
    # seasenselib outputs these as "analog_input_1" / "analog_input_2".
    for n in (1, 2):
        vname = f"analog_input_{n}"
        if vname not in dataset.data_vars:
            continue
        long_name = entry.get(f"analog_input_{n}")
        units = entry.get(f"analog_input_{n}_units")
        sn = entry.get(f"analog_input_{n}_serial_number")
        if long_name:
            dataset[vname].attrs["long_name"] = str(long_name)
        if units:
            dataset[vname].attrs["units"] = str(units)
        if sn:
            dataset[vname].attrs["sensor_serial_number"] = str(sn)

    # Strip placeholder units written by the RSK reader when a channel's units
    # field is absent from the instrument database; callers that need units must
    # verify against the sensor spec.
    bad_units = {"MISSING", "missing", ""}
    for vname, da in dataset.data_vars.items():
        units = da.attrs.get("units")
        if units in bad_units:
            del dataset[vname].attrs["units"]
            log.warning(
                "Variable '%s': units attr was '%s' (placeholder from instrument "
                "file) and has been removed.  Verify the sensor specification and "
                "set units manually if required.",
                vname,
                units,
            )
    # Turbidity often has no units at all (Seapoint: no units in the RSK table).
    if "turbidity" in dataset.data_vars and "units" not in dataset["turbidity"].attrs:
        log.warning(
            "Variable 'turbidity' has no units attribute.  Typical units are "
            "'FTU' (Seapoint) or 'NTU' (WET Labs).  Verify the sensor spec and "
            "add a units attribute to the output file if required."
        )

    # seasenselib attrs that duplicate our own provenance fields.
    for redundant in ("processor_level", "source_format_name"):
        dataset.attrs.pop(redundant, None)
    return dataset


def _people_counts(people: Mapping[str, str]) -> str:
    """Return ``"<n> PI, <m> contributor entries"`` for a people-attribute mapping."""
    n_pi = (
        len(people["principal_investigator"].split(", "))
        if people.get("principal_investigator")
        else 0
    )
    n_c = (
        len(people["contributor_name"].split("; "))
        if "contributor_name" in people
        else 0
    )
    return f"{n_pi} PI, {n_c} contributor entries"


def _cleaned(
    read: Callable[[], dict[str, str]], label: str
) -> tuple[dict[str, str], int]:
    """Return *read*'s people and how many warnings reading them logged."""
    with logger.count_warnings(attribution.__name__) as warned:
        people = read()
    if warned:
        log.info("  people (%s): %d warning(s) above", label, len(warned))
    return people, len(warned)


def _add_people(dataset: xr.Dataset, mooring: Mapping[str, Any]) -> xr.Dataset:
    """Add the people the file names, cleaned per OceanSITES 1.4, else the mooring YAML's ``people:``.

    The file's own lists win: the mooring YAML's block is used only when the file
    names no one (RODB headers carry no people), and is ignored, with a warning,
    when the file names someone. Either way a history line says where they came from.
    """
    people, n_warn = _cleaned(lambda: attribution.clean(dataset.attrs), "file")
    block = mooring.get("people")
    if people and block:
        log.warning(
            "  people: the file names its own people; the mooring YAML people: block "
            "is not used for this instrument"
        )
    elif not people and block:
        people, n_warn = _cleaned(
            lambda: attribution.people_from_block(block), "mooring YAML"
        )
        dataset.attrs.update(people)
        append_history(
            dataset,
            f"people: from the mooring YAML ({block.get('people_source') or 'no people_source given'}, "
            f"{_people_counts(people)}, {n_warn} warning{'' if n_warn == 1 else 's'})",
        )
        return dataset
    dataset.attrs.update(people)
    if any(k.startswith("originator_") for k in dataset.attrs):
        append_history(
            dataset,
            f"people: cleaned per OceanSITES 1.4 from originator_* ({_people_counts(people)}, "
            f"{n_warn} warning{'' if n_warn == 1 else 's'})",
        )
    return dataset


def _add_source(dataset: xr.Dataset, mooring: Mapping[str, Any]) -> xr.Dataset:
    """Add ``source_*`` (DOI, citation, license, acknowledgement, references) for the data.

    Field by field: the file's own value (its ``originator_*``) is kept; the
    mooring YAML's ``source:`` block fills the fields the file lacks; a field both give
    keeps the file's value, with a warning.
    """
    block = mooring.get("source")
    out, both = attribution.source_attrs(dataset.attrs, block)
    for message in both:
        log.warning(f"  {message}")
    if not out:
        return dataset
    dataset.attrs.update(out)
    own = [
        f
        for f in attribution.CITATION_FIELDS
        if f"source_{f}" in out and dataset.attrs.get(f"originator_{f}")
    ]
    given = [
        f for f in attribution.CITATION_FIELDS if f"source_{f}" in out and f not in own
    ]
    parts = []
    if own:
        parts.append(f"{', '.join(own)} from the file")
    if given:
        note = (block or {}).get("source_note") or "no source_note given"
        parts.append(f"{', '.join(given)} from the mooring YAML ({note})")
    append_history(dataset, f"source: {' | '.join(parts)}")
    return dataset


def _stage1_instrument(  # noqa: C901
    dataset: xr.Dataset, entry: dict[str, Any], mooring: dict[str, Any]
) -> xr.Dataset:
    """Apply stage 1's transforms to one instrument's raw dataset, in the order they run."""
    file_type = dataset.attrs.get("file_type") or entry.get("file_type", "")
    for issue in check_depth_key(entry, mooring.get("waterdepth")):
        log.warning(f"  [serial {entry.get('serial')}] {issue.message}")

    if file_type == "rdi-raw":
        dataset = _to_canonical_rdi(dataset, entry)
    if file_type in _NORTEK_TYPES:
        dataset = _apply_nortek_xyz(dataset)
    if str(entry.get("instrument", "")).lower() == "adcp":
        dataset = _set_adcp_orientation(dataset, entry, file_type)
        dataset = _set_adcp_beam_angle(dataset, entry)

    dataset = _rename_conductivity(dataset)
    dataset = _rename_slash_vars(dataset)
    # The SBE hex reader outputs ODO oxygen as 'oxygen' (umol/L) and 'oxygen_ml_l'
    # (mL/L); rename to the canonical names used by every file type.
    if "oxygen" in dataset.data_vars:
        dataset = dataset.rename({"oxygen": "dissolved_oxygen"})
    if "oxygen_ml_l" in dataset.data_vars:
        dataset = dataset.rename({"oxygen_ml_l": "dissolved_oxygen_ml_l"})
    # SBE ascii/hex temperature is ITS-90; the ASCII reader does not record it.
    if file_type in ("sbe-ascii", "sbe-hex") and "temperature" in dataset.data_vars:
        dataset["temperature"].attrs.setdefault("scale", "ITS-90")

    dataset = _rename_sensor_vars(dataset, entry)
    dataset = _drop_file_type_variables(dataset, file_type)
    # One sensor record per instrument, from the file and the instrument entry.
    dataset = sensors.build_record(
        dataset,
        entry,
        safe_serial(entry.get("serial", "")),
        maker="Sea-Bird Scientific" if file_type.startswith("sbe") else None,
        catalog=catalog.lookup(mooring, entry, _file_serial(dataset)),
    )
    dataset = _add_global_attributes(dataset, mooring)
    dataset = _add_sources(dataset, mooring)
    dataset = _add_instrument_metadata(dataset, entry, mooring)
    # The people an imported file names, cleaned once, here (its originator_*
    # stay as given).
    dataset = _add_people(dataset, mooring)
    dataset = _add_source(dataset, mooring)
    dataset = _apply_analog_and_unit_hygiene(dataset, entry)

    # A file whose units attribute is known to be wrong is corrected from the
    # mooring YAML (``units_override``) before the units pass reads it.
    dataset = _apply_units_override(dataset, entry)
    stated_units = {v: dataset[v].attrs.get("units") for v in dataset.data_vars}
    # Raises UnitsError on an unknown or missing unit for a registered variable.
    dataset = to_canonical_units(dataset, stage=1)
    # An imported file's units are the originator's word; check the values agree.
    if file_type in ("oceansites", "rodb"):
        _refuse_out_of_range(dataset, stated_units)
    if params.ADCP_BIN_DIM in dataset.dims and file_type in ("oceansites", "rodb"):
        append_history(
            dataset,
            f"imported ADCP: {dataset.sizes[params.ADCP_BIN_DIM]} bins, "
            + (
                "bin_pressure from the originator (no re-derivation)"
                if "bin_pressure" in dataset.data_vars
                else "bin depths fixed by the originator; bin_pressure from the "
                "head pressure in stage 3"
            ),
        )
    # The reader drops records with no time and counts them; say so in history.
    n_no_time = dataset.attrs.get("n_records_without_time")
    if n_no_time:
        append_history(
            dataset,
            f"dropped {int(n_no_time)} record(s) with no time at read "
            f"({dataset.attrs.get('source_file', 'raw file')})",
        )
    return dataset


def stage1(
    datasets: dict[str, xr.Dataset],
    mooring_dict: dict[str, Any] | None = None,
    *,
    mooring: dict[str, Any] | None = None,
) -> dict[str, xr.Dataset]:
    """Turn a mooring's raw datasets into stage-1 datasets.

    Pure function over datasets: no file I/O. Normalises names and units, adds the
    mooring and instrument metadata, rotates Nortek BEAM velocities to XYZ when the
    header's matrix is known, and marks each result ``processing_stage = 1``.

    Parameters
    ----------
    datasets : dict of str to xarray.Dataset
        Raw datasets keyed by cleaned serial, as ``read_mooring(mooring,
        stage=None, raw_dir=...)`` returns them.
    mooring_dict : dict
        The loaded mooring YAML.
    mooring : dict, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    dict of str to xarray.Dataset
        Stage-1 datasets keyed by serial, as their file will hold them (storage
        dtypes, time at the file's resolution), so each equals its file read back.

    Raises
    ------
    oceanarray.exceptions.StageError
        If a dataset already carries a ``processing_stage`` marker.
    oceanarray.exceptions.MooringError
        If a dataset's serial has no entry in the mooring YAML.
    oceanarray.config.unit_tables.UnitsError
        If a registered variable has an unknown or missing unit.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.stage1(mooring=)", mooring_dict, mooring, required="mooring_dict"
    )
    by_serial = {
        safe_serial(e.get("serial", "")): e
        for e in instrument_entries(mooring_dict)
        if isinstance(e, dict)
    }
    out: dict[str, xr.Dataset] = {}
    for serial, ds in datasets.items():
        marker = ds.attrs.get(_stage.STAGE_ATTR)
        if marker is not None:
            raise StageError(
                f"stage 1 expects raw datasets; {serial!r} is already stage "
                f"{int(marker)}."
            )
        entry = by_serial.get(serial)
        if entry is None:
            raise MooringError(
                f"{mooring_dict['name']}: dataset {serial!r} has no entry in the mooring "
                "mooring YAML; stage 1 needs the entry's metadata."
            )
        result = _stage1_instrument(ds.copy(deep=True), entry, mooring_dict)
        out[serial] = _stage.stamp(as_stored(result), 1)
    return out


class MooringProcessor:
    """Stage 1 for a mooring: read each raw file, apply :func:`stage1`, write.

    .. deprecated:: 0.6.0
        Removed in 0.7.0; see the migration page.
    """

    # Supported format keys, single-sourced from ``parameters.ALL_FILE_TYPES`` so the
    # stage1 gate and the YAML validator cannot drift.
    SUPPORTED_FILE_TYPES = params.ALL_FILE_TYPES

    def __init__(self, *, raw_dir: str, proc_dir: str) -> None:
        """Initialize the processor with cruise-level raw and proc directories.

        Parameters
        ----------
        raw_dir : str
            Cruise-level raw data directory. The pipeline appends ``/{mooring}/``
            internally (see :meth:`oceanarray.Paths.raw_mooring_dir`).
        proc_dir : str
            Cruise-level processed output directory. The pipeline appends
            ``/{mooring}/`` internally (see :meth:`oceanarray.Paths.mooring_dir`).

        """
        from oceanarray import _deprecated

        _deprecated.warn("oceanarray.pipeline.stage1.MooringProcessor")
        self._raw_dir = Path(raw_dir).expanduser()
        self._proc_dir = Path(proc_dir).expanduser()
        self.log_file = None

    def _rel(self, path: Path) -> str:
        """Return a short display path relative to proc_dir or raw_dir."""
        roots = [r for r in (self._proc_dir, self._raw_dir) if r]
        for root in roots:
            try:
                return str(path.relative_to(root))
            except ValueError:
                continue
        return path.name

    def process_mooring(
        self,
        mooring_name: str,
        output_path: str | None = None,
        serials: list[str] | None = None,
        force: bool = False,
    ) -> bool:
        """Process a single mooring's data.

        Args:
            mooring_name: Name of the mooring to process
            output_path: Optional custom output path. If None, uses default structure.
            serials: Optional list of serial numbers to process; if None, process all.
            force: Re-process even if output already exists.

        Returns
        -------
            bool: True if processing completed successfully, False otherwise

        """
        if output_path is None:
            output_path = paths.Paths(proc_dir=self._proc_dir).mooring_dir(mooring_name)
        else:
            output_path = Path(output_path) / mooring_name
        output_path.mkdir(parents=True, exist_ok=True)

        with StageLog(mooring_name, "stage1", output_path) as log:
            self.log_file = log.file
            log(f"Processing mooring: {mooring_name}")

            mooring_path = output_path / f"{mooring_name}.mooring.yaml"
            if not mooring_path.exists():
                log(f"ERROR: Configuration file not found: {mooring_path}")
                return False
            try:
                mooring_dict = _mooring.load(mooring_path)
            except (OSError, KeyError, ValueError) as e:
                log(f"ERROR: Failed to load configuration: {e}")
                return False

            readers = _attach_reader_logs(log.file)
            try:
                run = _stage1_files(
                    mooring_dict,
                    output_path,
                    self._raw_dir,
                    folder=mooring_name,
                    serials=serials,
                    force=force,
                    log=log,
                    rel=self._rel,
                )
            except (MooringError, StageError) as e:
                log(f"ERROR: {e}")
                return False
            finally:
                _detach_reader_logs(readers)
            # Partial success is still success: instruments that processed are written
            # and the record summary reports which succeeded and which failed.
            return run.matched > len(run.failed)


_ReaderLogState = tuple[logging.Logger, int, bool, logging.Handler | None]


def _attach_reader_logs(log_file: Path) -> list[_ReaderLogState]:
    """Send the raw readers' library logs (seasenselib, pycnv) to *log_file* only."""
    # Each state is the logger's previous level and propagation plus the handler
    # added, which _detach_reader_logs uses to undo this.
    added: list[_ReaderLogState] = []
    for lib_logger_name in ("seasenselib", "pycnv"):
        lib_log = logging.getLogger(lib_logger_name)
        state = (lib_log, lib_log.level, lib_log.propagate)
        lib_log.setLevel(logging.INFO)
        lib_log.propagate = False
        if not any(
            isinstance(h, logging.FileHandler) and h.baseFilename == str(log_file)
            for h in lib_log.handlers
        ):
            fh = logging.FileHandler(log_file, mode="a", encoding="utf-8")
            fh.setFormatter(logging.Formatter("%(name)s %(levelname)s %(message)s"))
            lib_log.addHandler(fh)
            added.append((*state, fh))
        else:
            # Handler already there: None, so detaching leaves it in place.
            added.append((*state, None))
    return added


def _detach_reader_logs(states: list[_ReaderLogState]) -> None:
    """Undo :func:`_attach_reader_logs`: remove the handlers, restore level and propagation."""
    for lib_log, level, propagate, handler in states:
        if handler is not None:
            lib_log.removeHandler(handler)
            handler.close()
        lib_log.setLevel(level)
        lib_log.propagate = propagate


def _stage1_file(
    entry: dict[str, Any],
    mooring: dict[str, Any],
    mooring_dir: Path,
    raw_dir: Path | None,
    *,
    folder: str,
    force: bool,
    log: Callable[..., None],
    rel: Callable[[Path], str],
) -> tuple[str, Any]:
    """Read, transform and write one instrument; return ``(status, detail)``."""
    # One failed instrument is logged and does not abort the mooring; a
    # RuntimeError (a registry inconsistency, a package bug) does.
    instrument = entry.get("instrument", "unknown")
    serial = entry.get("serial", "unknown")
    if entry.get("skip"):
        reason = entry.get("skip_reason", "marked skip:true in YAML")
        log(f"SKIP {instrument} {serial}: {reason}")
        return "skipped", None

    try:
        raw = resolve_raw_file(entry, mooring, raw_dir, folder=folder)
    except MooringError:
        log(
            f"FILENAME MISSING: Skipping {instrument}:{serial}. "
            f"YAML is missing 'filename' and no standard file was found."
        )
        return "failed", f"{instrument} {serial}: no raw file named or found"

    logger.status("instr", f"{instrument} {serial}")
    output_dir = mooring_dir / raw.instrument_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    clean = safe_serial(serial)
    output_file = paths.stage_file(
        mooring_dir,
        mooring_name=mooring["name"],
        instrument=raw.instrument_dir,
        serial=clean,
        stage=1,
        tag=raw.tag,
    )
    # Skip only if the output is present and newer than its raw input. The
    # mooring YAML is deliberately not a staleness source; force regenerates.
    if should_skip_regeneration(output_file, force, False, *raw.paths):
        logger.status("skip", rel(output_file))
        return "kept", output_file

    try:
        dataset = read_raw_file(raw)
    except Exception as e:  # noqa: BLE001 — seasenselib wraps any load failure (corrupt file, missing header) in RuntimeError; one unreadable file must not abort the mooring
        log(f"EXCEPT: Error reading file {rel(raw.path)}: {e}")
        return "failed", f"{instrument} {serial}: {e}"

    try:
        dataset = _join_raw(dataset, raw.entry, mooring)
        dataset = stage1({clean: dataset}, mooring)[clean]
        logger.status("file", rel(output_file))
        return "written", write(dataset, output_file, overwrite=True)
    except RuntimeError:
        # A registry inconsistency (to_canonical_units raises RuntimeError, not
        # UnitsError) is a package bug, not a bad instrument — abort the run.
        raise
    except Exception as e:  # noqa: BLE001 — UnitsError (bad units) and any seasenselib read error: log the file and skip this one instrument
        log(f"ERROR: Failed to process {rel(raw.path)}: {e}")
        return "failed", f"{instrument} {serial}: {e}"


def _stage1_files(  # noqa: C901
    mooring: dict[str, Any],
    mooring_dir: Path,
    raw_dir: Path | None,
    *,
    folder: str,
    serials: list[str] | None = None,
    force: bool = False,
    log: Callable[..., None] = print,
    rel: Callable[[Path], str] = lambda p: p.name,
) -> _stage.StageRun:
    """Run stage 1 over one mooring's raw files, writing each instrument's file."""
    # Raw root: {raw_dir}/{folder}/; an absolute YAML 'directory:' overrides it.
    override = mooring.get("directory")
    if override and Path(override).is_absolute():
        log(
            f"WARNING: using 'directory: {override}' from YAML "
            f"as raw root override (ignoring --raw-dir)"
        )
        if not Path(override).exists():
            raise MooringError(f"Input directory not found: {override}")
    else:
        if raw_dir is None:
            raise MooringError("stage 1 needs raw_dir= to find the raw files.")
        raw_mooring_dir = paths.Paths(raw_dir=raw_dir).raw_mooring_dir(folder)
        if not raw_mooring_dir.exists():
            raise MooringError(f"Raw mooring directory not found: {raw_mooring_dir}")

    instrument_list = instrument_entries(mooring)
    inline_instruments = extract_inline_instruments(mooring.get("inline") or [])
    if inline_instruments:
        log(
            f"Found {len(inline_instruments)} instrument(s) in 'inline' list: "
            + ", ".join(str(ic.get("serial", "?")) for ic in inline_instruments)
        )
    if serials:
        wanted = {safe_serial(s) for s in serials}
        instrument_list = [
            ic for ic in instrument_list if safe_serial(ic.get("serial", "")) in wanted
        ]
        log(
            f"Filtered to {len(instrument_list)} instrument(s) matching serial(s): "
            f"{', '.join(serials)}"
        )

    run = _stage.StageRun()
    for entry in instrument_list:
        run.matched += 1
        status, detail = _stage1_file(
            entry,
            mooring,
            mooring_dir,
            raw_dir,
            folder=folder,
            force=force,
            log=log,
            rel=rel,
        )
        if status == "written":
            run.written.append(detail)
            run.files.append(detail)
        elif status == "kept":
            run.files.append(detail)
        elif status == "failed":
            run.failed.append(detail)
            run.failed_serials.append(safe_serial(entry.get("serial", "")))

    log(
        f"Completed processing: {run.matched - len(run.failed)}/{run.matched} "
        "instruments successful"
    )
    if run.matched == 0:
        log("No instruments matched — nothing processed.")
    return run
