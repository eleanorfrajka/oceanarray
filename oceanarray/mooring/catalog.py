"""The sensor catalog: what each instrument is, by serial, for its sensor record.

A mooring YAML names one catalog (``sensor_catalog:``, a path relative to the YAML);
see :ref:`sensor_catalog` for the format. It holds no calibrations. Stage 1 uses it
when an entry names no ``sensor_model``.
"""

from __future__ import annotations

import functools
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import xarray as xr
import yaml

from oceanarray import _deprecated, originator_flags
from oceanarray.exceptions import MooringError
from oceanarray.paths import PathLike

#: The maker's label prefix of each instrument type, as the catalog keys it.
PREFIX: dict[str, str] = {"microcat": "37-"}

#: The mooring YAML key that names the catalog file.
KEY = "sensor_catalog"

#: Record attributes a model gives (the pressure choice adds ``sensor_model`` and
#: ``sensor_model_vocabulary``).
MODEL_ATTRS: tuple[str, ...] = (
    "long_name",
    "sensor_type",
    "sensor_type_vocabulary",
    "sensor_maker",
    "sensor_maker_vocabulary",
)

#: The two ways a model is listed, by whether the instrument measured pressure.
PRESSURE_KEYS: tuple[str, str] = ("with_pressure", "without_pressure")

#: Our flags that say a pressure value was measured and good enough to keep.
_GOOD = (1, 2)


def catalog_key(instrument: str, serial: object) -> str | None:
    """Return the catalog key of an instrument (``"37-12046"``), or None for an uncovered type.

    Parameters
    ----------
    instrument : str
        The entry's ``instrument`` (e.g. ``"microcat"``).
    serial : object
        The serial (``12046`` or ``"12046"``).

    Returns
    -------
    str or None
        The key, or None when *instrument* has no prefix in :data:`PREFIX`.
    """
    prefix = PREFIX.get(str(instrument or "").lower())
    return f"{prefix}{str(serial).strip()}" if prefix else None


def _problems(data: object) -> list[str]:
    """Return what is wrong with a parsed catalog (an empty list when it is usable)."""
    if not isinstance(data, dict) or not isinstance(data.get("instruments"), dict):
        return ["no 'instruments:' mapping at the top"]
    models = data.get("models") or {}
    if not isinstance(models, dict):
        return ["'models:' is not a mapping"]
    out = []
    for name, model in models.items():
        for key in PRESSURE_KEYS:
            entry = model.get(key) if isinstance(model, dict) else None
            if not isinstance(entry, dict) or not entry.get("sensor_model"):
                out.append(f"model {name!r}: no {key}: sensor_model")
    for key, entry in data["instruments"].items():
        if not isinstance(entry, dict):
            out.append(f"{key}: not a mapping (model, pumped, sources)")
            continue
        if entry.get("pumped") is not None and not isinstance(entry["pumped"], bool):
            out.append(f"{key}: pumped {entry['pumped']!r} is not true or false")
        model = entry.get("model")
        if model is not None and model not in models:
            out.append(f"{key}: model {model!r} is not under 'models:'")
    return out


@functools.lru_cache(maxsize=8)
def _load(path: str, mtime: float) -> dict[str, Any]:  # noqa: ARG001 — mtime keys the cache
    """Read and check a catalog file (cached per path and modification time)."""
    try:
        data = yaml.safe_load(Path(path).read_text())
    except (OSError, yaml.YAMLError) as e:
        raise MooringError(f"sensor_catalog {path}: cannot be read: {e}") from e
    if problems := _problems(data):
        raise MooringError(f"sensor_catalog {path}: " + "; ".join(problems))
    return data


def load(path: PathLike) -> dict[str, Any]:
    """Return a checked catalog: ``{"models": {...}, "instruments": {...}}``.

    Parameters
    ----------
    path : str or pathlib.Path
        The catalog file.

    Returns
    -------
    dict
        The parsed catalog.

    Raises
    ------
    MooringError
        When the file cannot be read or a model or instrument entry is incomplete.
    """
    path = Path(path)
    if not path.is_file():
        raise MooringError(f"sensor_catalog {path}: no such file")
    return _load(str(path.resolve()), path.stat().st_mtime)


def _serials(entry: Mapping[str, Any], file_serial: object) -> list[str]:
    """Return the serials to look up: the entry's, then the file's (``12046.0`` → ``12046``)."""
    out = []
    for value in (entry.get("serial"), file_serial):
        text = str(value or "").strip()
        if text.endswith(".0") and text[:-2].isdigit():
            text = text[:-2]
        if text and text not in out:
            out.append(text)
    return out


def lookup(
    mooring_dict: Mapping[str, Any] | None = None,
    entry: Mapping[str, Any] | None = None,
    file_serial: object = None,
    *,
    mooring: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Return what the mooring's catalog says of one instrument, or ``{}``.

    Looked up by the entry's serial, then by the file's serial, since an imported
    instrument may be named by a label such as ``MC76``.

    Parameters
    ----------
    mooring_dict : Mapping
        The mooring YAML, with ``sensor_catalog`` made absolute by :func:`oceanarray.mooring.load`.
    entry : Mapping
        The instrument's entry (``instrument``, ``serial``).
    file_serial : object, optional
        The serial the instrument's file states.
    mooring : Mapping, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    dict
        The catalog entry (``model``, ``pumped``, ``sources``) plus ``catalog_key``,
        ``catalog_file`` and, when it names a model, ``model_attrs``.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mooring.catalog.lookup(mooring=)",
        mooring_dict,
        mooring,
        required="mooring_dict",
    )
    if entry is None:
        raise TypeError("lookup() missing required argument: 'entry'")
    path = mooring_dict.get(KEY)
    if not path:
        return {}
    data = load(path)
    for serial in _serials(entry, file_serial):
        key = catalog_key(entry.get("instrument", ""), serial)
        if key is not None and key in data["instruments"]:
            found = dict(data["instruments"][key])
            found.update(catalog_key=key, catalog_file=Path(path).name)
            if found.get("model") is not None:
                found["model_attrs"] = data["models"][found["model"]]
            return found
    return {}


def measured_pressure(ds: xr.Dataset) -> tuple[bool, str]:
    """Return whether an instrument measured pressure, and why.

    It did when its file has pressure values and, if the originator flagged them, at
    least one is flagged good (1) or probably good (2), or none was quality-controlled
    (all 0). Pressure flagged only interpolated (8), bad or missing was not measured.

    Parameters
    ----------
    ds : xarray.Dataset
        The instrument's stage-1 dataset.

    Returns
    -------
    measured : bool
        Whether to use the model's "with pressure" entry.
    why : str
        One phrase for the log.
    """
    if "pressure" not in ds.data_vars:
        return False, "no pressure values"
    here = np.isfinite(ds["pressure"].values)
    if not here.any():
        return False, "no pressure values"
    if "pressure_qc_originator" not in ds.data_vars:
        return True, "pressure values, not flagged"
    lut = {
        num: ours
        for num, _, ours in originator_flags.flag_translation(
            ds["pressure_qc_originator"]
        )
        if ours is not None
    }
    # Only the samples with a value: a gap flagged 9 says nothing of the sensor.
    raw = np.asarray(ds["pressure_qc_originator"].values)[here]
    ours = np.vectorize(lambda n: lut.get(int(n), 0), otypes=[np.int8])(raw)
    if np.isin(ours, _GOOD).any():
        return True, "pressure flagged good"
    if (ours == 0).all():
        # Not quality-controlled is not the same as not measured.
        return True, "pressure values, not quality-controlled (flag 0)"
    seen = ", ".join(f"{f}: {int((ours == f).sum())}" for f in np.unique(ours).tolist())
    return False, f"pressure values, but none flagged good (flags {seen})"


def record_attrs(found: Mapping[str, Any], measured: bool) -> dict[str, str]:
    """Return the sensor-record attributes a catalog entry gives, or ``{}``.

    Parameters
    ----------
    found : Mapping
        From :func:`lookup`.
    measured : bool
        From :func:`measured_pressure`: the ``with_pressure`` or ``without_pressure`` entry.

    Returns
    -------
    dict of str to str
        The model's :data:`MODEL_ATTRS`, ``sensor_model``, ``sensor_model_vocabulary``,
        ``long_name`` (else ``sensor_model``), ``sensor_model_source`` and, when
        stated, ``sensor_pumped``.
    """
    out: dict[str, str] = {}
    model = found.get("model_attrs") or {}
    if model:
        out.update({k: str(model[k]) for k in MODEL_ATTRS if model.get(k)})
        chosen = model[PRESSURE_KEYS[0] if measured else PRESSURE_KEYS[1]]
        out["sensor_model"] = str(chosen["sensor_model"])
        if chosen.get("sensor_model_vocabulary"):
            out["sensor_model_vocabulary"] = str(chosen["sensor_model_vocabulary"])
        out.setdefault("long_name", out["sensor_model"])
        out["sensor_model_source"] = sensor_model_source(found)
    if isinstance(found.get("pumped"), bool):
        out["sensor_pumped"] = str(found["pumped"]).lower()
    return out


def catalog_sha256(
    mooring_dict: Mapping[str, Any] | None = None,
    records: list[Mapping[str, Any]] | None = None,
    *,
    mooring: Mapping[str, Any] | None = None,
) -> str:
    """Return the SHA-256 of the catalog entries for these instruments, or ``""``.

    Entries match a record by ``sensor_serial_number`` or
    ``originator_sensor_serial_number``; only they and their models count.

    Parameters
    ----------
    mooring_dict : Mapping
        The mooring YAML (``sensor_catalog``).
    records : list of Mapping
        The attributes of each sensor record (``SENSOR_*``) of a stack.
    mooring : Mapping, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    str
        The hex digest; ``""`` with no catalog, ``"unreadable"`` if it cannot be read.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mooring.catalog.catalog_sha256(mooring=)",
        mooring_dict,
        mooring,
        required="mooring_dict",
    )
    if records is None:
        raise TypeError("catalog_sha256() missing required argument: 'records'")
    import hashlib
    import json

    path = mooring_dict.get(KEY)
    if not path:
        return ""
    try:
        data = load(path)
    except MooringError:
        return "unreadable"
    found = {}
    for attrs in records:
        for serial in _serials(
            {"serial": attrs.get("sensor_serial_number")},
            attrs.get("originator_sensor_serial_number"),
        ):
            for prefix in PREFIX.values():
                if (key := f"{prefix}{serial}") in data["instruments"]:
                    entry = data["instruments"][key]
                    found[key] = {
                        **entry,
                        "model_attrs": data["models"].get(entry.get("model"), {}),
                    }
    text = json.dumps(found, sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()


def sensor_model_source(found: Mapping[str, Any]) -> str:
    """Return a catalog entry's ``sources`` as one line (``"report.pdf p.46: text; ..."``).

    Parameters
    ----------
    found : Mapping
        A catalog entry from :func:`lookup`.

    Returns
    -------
    str
        The sources joined by ``"; "``, or ``""`` when there are none.
    """
    parts = []
    for src in found.get("sources") or []:
        if isinstance(src, Mapping):
            page = f" p.{src['pdf_page']}" if src.get("pdf_page") is not None else ""
            text = f": {src['text']}" if src.get("text") else ""
            parts.append(f"{src.get('report', '')}{page}{text}".strip())
        elif src:
            parts.append(str(src))
    return "; ".join(parts)
