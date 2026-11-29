"""The processing-stage marker that records and enforces stage order.

:func:`stamp` writes ``processing_stage``; :func:`require` refuses a dataset at the wrong
stage. A file with no marker is, for one release, a WARNING and taken as expected.
"""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from oceanarray import provenance
from oceanarray.exceptions import StageError
from oceanarray.history import append_history
from oceanarray.mooring.instruments import resolve_nominal_depth

log = logging.getLogger(__name__)

STAGE_ATTR = "processing_stage"


#: Attributes of the instrument's identity scalars.
IDENTITY_ATTRS: dict[str, dict[str, str]] = {
    "instrument_depth": {
        "units": "m",
        "long_name": "nominal instrument depth",
        "positive": "down",
        "comment": "typical depth as deployed: water depth (bathymetry) less the "
        "instrument's height above the seabed, from the mooring YAML",
    },
    "instrument_serial": {
        "long_name": "the instrument's serial number; shared by all bins of one ADCP"
    },
}


#: The names stage files before 0.6.1 gave the identity scalars.
OLD_IDENTITY_NAMES: dict[str, str] = {
    "InstrDepth": "instrument_depth",
    "serial_number": "instrument_serial",
}


def normalize_identity_names(ds: xr.Dataset) -> xr.Dataset:
    """Return *ds* with ``InstrDepth`` → ``instrument_depth`` and ``serial_number`` → ``instrument_serial`` (since 0.6.1).

    Parameters
    ----------
    ds : xarray.Dataset
        A stage file or stack, of any version.

    Returns
    -------
    xarray.Dataset
        With :data:`IDENTITY_ATTRS`; *ds* itself when it has neither old name.
    """
    renames = {
        old: new
        for old, new in OLD_IDENTITY_NAMES.items()
        if old in ds.variables and new not in ds.variables
    }
    if not renames:
        return ds
    ds = ds.rename(renames)
    for new in renames.values():
        var = ds[new].variable
        values = var.values.astype(str) if new == "instrument_serial" else var.values
        ds[new] = xr.Variable(var.dims, values, IDENTITY_ATTRS[new])
    return ds


def nominal_depths(ds: xr.Dataset) -> np.ndarray | None:
    """Return a product's nominal depths (m): ``instrument_depth``, else water depth minus hab.

    Parameters
    ----------
    ds : xarray.Dataset
        A stage file (0-d), a stack (per level), or a Stack cat (its ``nominal_depth``).

    Returns
    -------
    numpy.ndarray or None
        The depths (NaN where unknown); None without a source.
    """
    if "N_DEPTHS" in ds.dims:
        return ds["nominal_depth"].values.astype(float)
    ds = normalize_identity_names(ds)
    depth = ds["instrument_depth"] if "instrument_depth" in ds.variables else None
    if depth is not None and ("N_LEVELS" not in ds.dims or depth.ndim == 1):
        return np.asarray(depth.values, dtype=float)
    habs = ds["hab"].values if "hab" in ds.variables else ds.attrs.get("hab")
    if habs is None:
        return None
    waterdepth = ds.attrs.get("waterdepth")
    found = [
        resolve_nominal_depth({"hab": hab}, waterdepth).depth
        for hab in np.atleast_1d(np.asarray(habs, dtype=object))
    ]
    if all(d is None for d in found):
        return None
    values = np.array([np.nan if d is None else d for d in found], dtype=float)
    return values if np.ndim(habs) else values.reshape(())


def identity_variables(
    entry: Mapping, waterdepth: float | None
) -> dict[str, xr.Variable]:
    """Return an instrument's ``instrument_serial`` and ``instrument_depth`` scalars, where known.

    Parameters
    ----------
    entry : Mapping
        The instrument entry of the mooring YAML.
    waterdepth : float or None
        The mooring's water depth (m).

    Returns
    -------
    dict of str to xarray.Variable
        The depth carries its ``depth_source``.
    """
    out = {}
    if entry.get("serial") is not None:
        out["instrument_serial"] = xr.Variable(
            (), str(entry["serial"]), IDENTITY_ATTRS["instrument_serial"]
        )
    depth, source = resolve_nominal_depth(dict(entry), waterdepth)
    if depth is not None:
        out["instrument_depth"] = xr.Variable(
            (), depth, {**IDENTITY_ATTRS["instrument_depth"], "depth_source": source}
        )
    return out


def iso_time(value: object) -> str:
    """Return an instant as ISO 8601 UTC to the second, ``YYYY-MM-DDThh:mm:ssZ`` (OceanSITES §2.2).

    Parameters
    ----------
    value : object
        Anything :class:`pandas.Timestamp` accepts.

    Returns
    -------
    str
    """
    ts = pd.Timestamp(value)
    if ts.tzinfo is not None:
        ts = ts.tz_convert("UTC")
    return ts.strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass
class StageRun:
    """What one stage did to a mooring's files.

    Attributes
    ----------
    written : list of pathlib.Path
        The stage files written.
    files : list of pathlib.Path
        Every requested stage file now present, written or kept, in YAML order.
    failed : list of str
        One message per failed instrument.
    failed_serials : list of str
        The (cleaned) serials of those instruments.
    matched : int
        Instruments asked for, skipped ones included.
    """

    written: list[Path] = field(default_factory=list)
    files: list[Path] = field(default_factory=list)
    failed: list[str] = field(default_factory=list)
    failed_serials: list[str] = field(default_factory=list)
    matched: int = 0


#: What each stage did, as its ``history`` entry says it.
STAGE_WORDS: dict[int, str] = {
    1: "read into oceanarray's variable names and units",
    2: "trimmed to the deployment window",
    3: "checked (automatic tests, originator flags translated) and derived variables added",
}


def stamp(
    ds: xr.Dataset,
    stage: int,
    *,
    source: str | None = None,
    inferred: bool = False,
) -> xr.Dataset:
    """Return a copy of *ds* marked as the output of *stage*, with a ``history`` line.

    Parameters
    ----------
    ds : xarray.Dataset
        The dataset to mark.
    stage : int
        The stage that produced *ds* (1, 2 or 3).
    source : str or None, optional
        Recorded as ``source_file`` unless one exists.
    inferred : bool, optional
        The stage was read off an unmarked file's name; the history says so.

    Returns
    -------
    xarray.Dataset
    """
    out = ds.copy()
    out.attrs[STAGE_ATTR] = int(stage)
    note = f"stage {int(stage)}: {STAGE_WORDS.get(int(stage), 'written')} (processing_stage {int(stage)})"
    if inferred:
        note += " inferred from filename"
    append_history(out, note)
    if source is not None:
        out.attrs["source_file"] = source
    # The version that ran this stage stays with the file through later stages.
    out.attrs[provenance.stage_version_attr(stage)] = provenance.version_attrs()[
        provenance.VERSION_ATTR
    ]
    return out


def require(
    datasets: Mapping[str, xr.Dataset] | Sequence[xr.Dataset],
    stage: int,
    next_stage: int,
) -> None:
    """Raise :class:`StageError` unless every dataset is at *stage* before *next_stage*.

    Parameters
    ----------
    datasets : Mapping of str to xarray.Dataset, or sequence of xarray.Dataset
        The datasets about to enter *next_stage*.
    stage : int
        The stage they must be at.
    next_stage : int
        The stage about to run, for messages.

    Raises
    ------
    StageError
        A marker other than *stage*.
    """
    items = datasets.items() if isinstance(datasets, Mapping) else enumerate(datasets)
    for key, ds in items:
        marker = ds.attrs.get(STAGE_ATTR)
        if marker is None:
            log.warning(
                "stage %s: dataset %r has no '%s' marker; "
                "assuming stage %s (written before the marker existed).",
                next_stage,
                key,
                STAGE_ATTR,
                stage,
            )
            continue
        if int(marker) != stage:
            raise StageError(
                f"stage {next_stage} expects stage-{stage} datasets; {key!r} is "
                f"stage {int(marker)} — run stage {stage} first."
            )
