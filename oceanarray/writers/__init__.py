"""Writing datasets to disk (encoding, compression, storage dtypes); writers do not change data.

:func:`~oceanarray.writers.netcdf.write` is the one netCDF seam.
"""

from __future__ import annotations

from oceanarray.writers.netcdf import write

__all__ = ["write"]
