"""Quick dataset inspection helpers for notebooks: :func:`variables` and :func:`attributes` tables.

Each takes an xarray Dataset or a netCDF path; no plotting involved.
"""

import os
from typing import Any

import xarray as xr
from pandas import DataFrame

from oceanarray import _deprecated

_Data = str | os.PathLike[str] | xr.Dataset


def variables(ds: _Data | None = None, *, data: _Data | None = None) -> Any:
    """Return a styled table of the variables in *ds*.

    Parameters
    ----------
    ds : str, os.PathLike or xarray.Dataset
        A path to a netCDF file, or an xarray Dataset.
    data : str, os.PathLike or xarray.Dataset, optional
        Deprecated name of *ds*; removed in 0.8.0.

    Returns
    -------
    pandas.io.formats.style.Styler
        A styled table with columns ``dims``, ``name``, ``units``, ``comment``,
        ``standard_name``, and ``dtype``, indexed by variable name.

    """
    ds = _deprecated.resolve_keyword(
        "oceanarray.inspect.variables(data=)", ds, data, required="ds"
    )
    if isinstance(ds, (str, os.PathLike)):
        print(f"information is based on file: {ds}")
        dataset = xr.open_dataset(ds)
    elif isinstance(ds, xr.Dataset):
        print("information is based on xarray Dataset")
        dataset = ds
    else:
        raise TypeError("Input data must be a file path or an xarray Dataset")

    try:
        info = {}
        for i, key in enumerate(dataset.variables):
            var = dataset.variables[key]
            dims = var.dims[0] if len(var.dims) == 1 else "string"
            info[i] = {
                "name": str(key),
                "dims": dims,
                "units": var.attrs.get("units", ""),
                "comment": var.attrs.get("comment", ""),
                "standard_name": var.attrs.get("standard_name", ""),
                "dtype": str(var.dtype),
            }
    finally:
        # Close only a dataset we opened here, never the caller's.
        if isinstance(ds, (str, os.PathLike)):
            dataset.close()

    columns = ["dims", "name", "units", "comment", "standard_name", "dtype"]
    df = DataFrame(info).T if info else DataFrame(columns=columns)
    dim = df["dims"]
    dim[dim.str.startswith("str")] = "string"
    df["dims"] = dim

    return (
        df.sort_values(["dims", "name"])
        .reset_index(drop=True)
        .loc[:, columns]
        .set_index("name")
        .style
    )


def attributes(ds: _Data | None = None, *, data: _Data | None = None) -> Any:
    """Return a table of the global attributes of *ds*.

    Parameters
    ----------
    ds : str, os.PathLike or xarray.Dataset
        A path to a netCDF file, or an xarray Dataset.
    data : str, os.PathLike or xarray.Dataset, optional
        Deprecated name of *ds*; removed in 0.8.0.

    Returns
    -------
    pandas.DataFrame
        A table with columns ``Attribute``, ``Value``, and ``DType``.

    """
    ds = _deprecated.resolve_keyword(
        "oceanarray.inspect.attributes(data=)", ds, data, required="ds"
    )
    if isinstance(ds, (str, os.PathLike)):
        print(f"information is based on file: {ds}")
        dataset = xr.open_dataset(ds)
    elif isinstance(ds, xr.Dataset):
        print("information is based on xarray Dataset")
        dataset = ds
    else:
        raise TypeError("Input data must be a file path or an xarray Dataset")

    try:
        info = {}
        for i, key in enumerate(dataset.attrs):
            value = dataset.attrs[key]
            info[i] = {
                "Attribute": key,
                "Value": value,
                "DType": type(value).__name__,
            }
    finally:
        # Close only a dataset we opened here, never the caller's.
        if isinstance(ds, (str, os.PathLike)):
            dataset.close()

    return DataFrame(info).T
