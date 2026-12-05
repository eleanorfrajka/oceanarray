"""Reader for oceanarray's own netCDF files (stage, stack, grid): a plain :func:`xarray.open_dataset`.

Originator netCDF goes through :mod:`oceanarray.readers.oceansites`.
"""

from pathlib import Path

import xarray as xr

from oceanarray.paths import PathLike


def read_netcdf(path: PathLike) -> xr.Dataset:
    """Open an oceanarray netCDF file and return it unchanged.

    Parameters
    ----------
    path : str or pathlib.Path
        The netCDF file.

    Returns
    -------
    xarray.Dataset
        The dataset as stored.
    """
    return xr.open_dataset(Path(path), engine="netcdf4")
