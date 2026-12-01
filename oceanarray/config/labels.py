"""Labels for figures and pages: the name from the registry, the unit from the data.

The registry is :data:`~oceanarray.config.parameters.VARIABLES`;
:func:`~oceanarray.config.unit_tables.unit_label` spells the unit.
"""

import xarray as xr

from oceanarray.config.parameters import VARIABLES
from oceanarray.config.unit_tables import UnitsError, resolve_units, unit_label


def label_text(ds: xr.Dataset, var: str, *, prefix: str = "") -> str:
    """Return the label ``"{prefix}Name (unit)"`` of *var* in *ds*.

    Parameters
    ----------
    ds : xarray.Dataset
        The data drawn; *var* need not be in it.
    var : str
        Variable name.
    prefix : str, optional
        Prepended to the name.

    Returns
    -------
    str
        The name alone when there is no unit.
    """
    name, unit = _label_parts(ds, var)
    return f"{prefix}{name} ({unit})" if unit else f"{prefix}{name}"


def variable_unit_text(ds: xr.Dataset | xr.DataArray, var: str) -> str:
    """Return the unit :func:`label_text` shows for *var*; ``""`` if none.

    Parameters
    ----------
    ds : xarray.Dataset or xarray.DataArray
        The data drawn (of a data array, its coordinates).
    var : str
        Variable name.
    """
    return _label_parts(ds, var)[1]


def registry_label(var: str, *, prefix: str = "") -> str:
    """Return the label of *var* from the registry; *var* if unregistered.

    Parameters
    ----------
    var : str
        Variable name.
    prefix : str, optional
        Prepended to the name.
    """
    return label_text(xr.Dataset(), var, prefix=prefix)


def registry_unit(var: str) -> str:
    """Return the display unit of *var* from the registry; ``""`` if unregistered.

    Parameters
    ----------
    var : str
        Variable name.
    """
    return variable_unit_text(xr.Dataset(), var)


def _label_parts(ds: xr.Dataset | xr.DataArray, var: str) -> tuple[str, str]:
    """Return the name and the display unit of *var* in *ds* (or its coordinates)."""
    held = ds.coords if isinstance(ds, xr.DataArray) else ds.variables
    attrs = held[var].attrs if var in held else {}
    units = str(attrs.get("units", "")).strip()
    entry = VARIABLES.get(var)
    if entry is None:
        name = str(attrs.get("long_name", var))
        shown = unit_label(units, attrs.get("standard_name"))
    else:
        name = entry["label"]
        standard_name = entry.get("standard_name")
        if units and not _is_spelling_of(units, standard_name):
            standard_name = None
        shown = unit_label(units or entry["units"], standard_name)
    return name, "" if shown == "1" else shown


def _is_spelling_of(units: str, standard_name: str | None) -> bool:
    """Return whether *units* is a spelling of *standard_name*'s canonical unit.

    Only then may the standard name's fixed label (turbidity ``NTU``, practical
    salinity ``PSU``) stand for the data's unit.
    """
    try:
        resolve_units(units, standard_name)
    except UnitsError:
        return False
    return True


def _vlabel(var: str, prefix: str = "") -> str:
    """Return :func:`registry_label`, taking *prefix* by position as 0.6.2 did."""
    return registry_label(var, prefix=prefix)
