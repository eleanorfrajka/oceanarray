"""The instruments a mooring YAML lists: its entries and inline hardware serials."""

from __future__ import annotations

import math
import re
from typing import Any, NamedTuple

import pandas as pd

from oceanarray import _deprecated
from oceanarray.exceptions import MooringError

#: How a logsheet says a clock was not read at recovery.
_NO_CLOCK_READING: frozenset[str] = frozenset(
    {"", "unknown", "n/a", "na", "none", "not read", "-", "?"}
)


def is_missing_clock_reading(value: object) -> bool:
    """Return whether a recovery clock reading is absent: null, or a word such as ``unknown``.

    Parameters
    ----------
    value : object
        A ``computer_clock_at_recovery`` or ``instrument_clock_at_recovery`` value.

    Returns
    -------
    bool
        True for None, blank or a word such as ``unknown``, ``n/a`` or ``-``.

    Examples
    --------
    >>> is_missing_clock_reading("unknown"), is_missing_clock_reading("20260725T13:13:20")
    (True, False)
    """
    return value is None or str(value).strip().lower() in _NO_CLOCK_READING


def parse_clock_reading(value: object) -> pd.Timestamp | None:
    """Parse a recovery clock reading; return ``None`` if it is absent or unparseable.

    ISO-8601, compact ``YYYYMMDDTHH:MM:SS`` or time-only ``HH:MM:SS`` (only the
    computer − instrument difference is used). Stage 2, the check and the report share it.

    Parameters
    ----------
    value : object
        A recovery clock reading from a mooring entry.

    Returns
    -------
    pandas.Timestamp or None
        The reading (a time-only one on an arbitrary date), or None.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    if re.match(r"^\d{2}:\d{2}:\d{2}", s) and "T" not in s:
        s = f"2000-01-01T{s}"
    elif re.match(r"^\d{8}T", s):
        s = f"{s[:4]}-{s[4:6]}-{s[6:8]}T{s[9:]}"
    try:
        return pd.Timestamp(s)
    except (TypeError, ValueError):
        return None


def _is_time_only(value: object) -> bool:
    """Return whether a reading is a bare ``HH:MM:SS`` time of day (no date)."""
    s = str(value).strip()
    return bool(re.match(r"^\d{2}:\d{2}:\d{2}", s)) and "T" not in s


class _ClockCorrection(NamedTuple):
    """One instrument's recovery clock correction, resolved from its YAML entry."""

    seconds: float
    applied: bool
    reason: str
    source: str


def _stated_clock_drift(entry: dict[str, Any]) -> float:
    """Return ``clock_drift_seconds`` as a float, 0 if absent or non-numeric (tolerant; see :func:`clock_seconds`)."""
    try:
        return float(entry.get("clock_drift_seconds") or 0)
    except (TypeError, ValueError):
        return 0.0


def clock_seconds(entry: dict[str, Any], field: str) -> float:
    """Return a clock field (``clock_offset`` or ``clock_drift_seconds``) in seconds.

    ``None`` or ``""`` is 0.0; a non-numeric or non-finite value raises, so a
    hand-edited mistake fails at stage 2 and in the mooring check.

    Parameters
    ----------
    entry : dict
        One instrument entry of a mooring YAML.
    field : str
        ``"clock_offset"`` or ``"clock_drift_seconds"``.

    Returns
    -------
    float
        The value in seconds; 0.0 when absent.

    Raises
    ------
    MooringError
        For a non-numeric or non-finite value.
    """
    value = entry.get(field, 0)
    if value is None or value == "":
        return 0.0
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = None
    if number is None or not math.isfinite(number):
        serial = str(entry.get("serial", "unknown")).rstrip("* ")
        raise MooringError(
            f"{entry.get('instrument', 'instrument')} s/n {serial}: "
            f"{field}={value!r} is not a finite number of seconds"
        )
    return number


def resolve_clock_correction(entry: dict[str, Any]) -> _ClockCorrection:
    """Return the recovery clock correction for a mooring YAML instrument entry.

    The recovery readings (computer − instrument; time-only ones modulo 24 h) win over
    ``clock_drift_seconds``, which is used when they read ``unknown`` or are empty. The
    seconds are added to instrument time, positive when the clock was slow. The
    deployment ``clock_offset`` is separate.

    Parameters
    ----------
    entry : dict
        One instrument entry of a mooring YAML.

    Returns
    -------
    _ClockCorrection
        ``seconds``, ``applied`` (a non-zero correction is made), the history ``reason``
        and the ``source``: ``"recovery readings"``, ``"clock_drift_seconds"``,
        ``"not read"``, ``"unparseable"`` or ``"none"``.
    """
    comp = entry.get("computer_clock_at_recovery")
    inst = entry.get("instrument_clock_at_recovery")
    stated = _stated_clock_drift(entry)

    if comp is not None or inst is not None:
        if is_missing_clock_reading(comp) or is_missing_clock_reading(inst):
            if stated:
                return _ClockCorrection(
                    stated,
                    True,
                    f"clock corrected: clock_drift={stated:+.1f}s over deployment "
                    "(clock_drift_seconds; no clock reading at recovery)",
                    "clock_drift_seconds",
                )
            return _ClockCorrection(
                0.0, False, "clock: no reading at recovery, not corrected", "not read"
            )
        comp_t = parse_clock_reading(comp)
        inst_t = parse_clock_reading(inst)
        if comp_t is not None and inst_t is not None:
            drift = (comp_t - inst_t).total_seconds()
            if _is_time_only(comp) and _is_time_only(inst):
                # Both are times of day: wrap the difference into ±12 h so a pair
                # straddling midnight (23:59:50 vs 00:00:10) reads as −20 s, not +86 380 s.
                drift = ((drift + 43200) % 86400) - 43200
            if drift:
                return _ClockCorrection(
                    drift,
                    True,
                    f"clock corrected: clock_drift={drift:+.1f}s over deployment "
                    f"(computer={comp}, instrument={inst})",
                    "recovery readings",
                )
            return _ClockCorrection(
                0.0,
                False,
                "clock: not corrected, the recovery readings agree "
                f"(computer={comp}, instrument={inst})",
                "recovery readings",
            )
        # Present but neither a "missing" word nor a valid timestamp.
        return _ClockCorrection(
            0.0,
            False,
            f"clock: recovery reading is not a valid timestamp "
            f"(computer={comp!r}, instrument={inst!r})",
            "unparseable",
        )

    if stated:
        return _ClockCorrection(
            stated,
            True,
            f"clock corrected: clock_drift={stated:+.1f}s over deployment",
            "clock_drift_seconds",
        )
    return _ClockCorrection(
        0.0, False, "clock: no correction (no offset or recovery reading)", "none"
    )


def resolve_hab(entry: dict[str, Any]) -> float | None:
    """Return an entry's height above bottom (m), filled by orientation when ``hab`` is absent.

    Parameters
    ----------
    entry : dict
        One instrument entry of a mooring YAML.

    Returns
    -------
    float or None
        ``hab``; else ``hab_top`` for ``orientation`` ``"up"``/``"upward"``, else
        ``hab_bottom`` (also with no ``orientation``); None when that key is absent
        or not a number.

    Examples
    --------
    >>> resolve_hab({"hab_top": 425, "orientation": "up"})
    425.0
    >>> resolve_hab({"hab": "unknown"}) is None
    True
    """
    return _as_metres(_hab_as_written(entry))


def _hab_as_written(entry: dict[str, Any]) -> Any:
    """Return the entry's ``hab``, ``hab_top`` or ``hab_bottom`` (by orientation) as the YAML gives it."""
    if entry.get("hab") is not None:
        return entry["hab"]
    if str(entry.get("orientation", "") or "").lower() in ("up", "upward"):
        return entry.get("hab_top")
    return entry.get("hab_bottom")


class _NominalDepth(NamedTuple):
    """An instrument's nominal depth (m, positive down) and where it came from."""

    depth: float | None
    source: str


#: ``_NominalDepth.source`` values.
FROM_HAB = "waterdepth - hab"
FROM_ENTRY = "nominal_depth"
NO_DEPTH = "none"


def resolve_nominal_depth(entry: dict[str, Any], waterdepth: Any) -> _NominalDepth:
    """Return an instrument's nominal depth: its typical depth as deployed (m, positive down).

    ``waterdepth - hab`` when both are numbers (the hab is set by the mooring's
    construction), whatever ``nominal_depth`` says; otherwise ``nominal_depth``. A
    ``nominal_depth`` that disagrees with the hab is reported by the mooring check.

    Parameters
    ----------
    entry : dict
        The instrument entry of a mooring YAML.
    waterdepth : float or None
        The mooring's water depth (m, from the bathymetry).

    Returns
    -------
    _NominalDepth
        The depth (None without either) and its source: :data:`FROM_HAB`,
        :data:`FROM_ENTRY` or :data:`NO_DEPTH`.

    Examples
    --------
    >>> resolve_nominal_depth({"hab": 29.5, "nominal_depth": 670.5}, 685)
    _NominalDepth(depth=655.5, source='waterdepth - hab')
    >>> resolve_nominal_depth({"nominal_depth": 800}, None)
    _NominalDepth(depth=800.0, source='nominal_depth')
    """
    hab, depth = resolve_hab(entry), _as_metres(waterdepth)
    if hab is not None and depth is not None:
        return _NominalDepth(depth - hab, FROM_HAB)
    given = _as_metres(entry.get("nominal_depth"))
    if given is not None:
        return _NominalDepth(given, FROM_ENTRY)
    return _NominalDepth(None, NO_DEPTH)


def _as_metres(value: Any) -> float | None:
    """Return *value* as a float, or None when it is not a finite number ("unknown", "")."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def extract_inline_instruments(
    inline_list: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return the instrument entries of the YAML ``inline`` list, marked ``source: "inline"``.

    Only entries with an ``instrument`` and a ``filename`` or ``skip: true`` count. An
    entry's ``serial`` is split on its first comma: the first token is the serial
    (filenames, outputs), the rest ``beacon_id``.

    Parameters
    ----------
    inline_list : list of dict
        The ``inline`` list as parsed.

    Returns
    -------
    list of dict
        The normalised entries, in order.
    """
    result: list[dict[str, Any]] = []
    for entry in inline_list:
        if not isinstance(entry, dict):
            continue
        if "instrument" not in entry:
            continue
        if not entry.get("filename") and not entry.get("skip"):
            continue

        normalized: dict[str, Any] = dict(entry)

        serial_raw = str(entry.get("serial", ""))
        if "," in serial_raw:
            parts = [p.strip() for p in serial_raw.split(",")]
            normalized["serial"] = parts[0]
            normalized["beacon_id"] = ", ".join(parts[1:])

        normalized["source"] = "inline"
        result.append(normalized)
    return result


def instrument_entries(
    mooring_dict: dict[str, Any] | None = None, *, mooring: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    """Return a mooring's processable instruments: ``clamp`` (or legacy ``instruments``), then inline.

    A null ``clamp:`` or ``inline:`` is empty; ``hab`` is filled from ``hab_top`` or
    ``hab_bottom`` by orientation (:func:`resolve_hab`).

    Parameters
    ----------
    mooring_dict : dict
        A loaded mooring YAML.
    mooring : dict, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    list of dict
        One entry per instrument, in clamp-then-inline order.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mooring.instruments.instrument_entries(mooring=)",
        mooring_dict,
        mooring,
        required="mooring_dict",
    )
    clamp = mooring_dict.get("clamp")
    if clamp is None:
        clamp = mooring_dict.get("instruments")
    entries = list(clamp or []) + extract_inline_instruments(
        mooring_dict.get("inline") or []
    )
    # Fill hab from hab_bottom/hab_top by orientation (clamp and inline alike), so the
    # stack, the report and validate all read the same resolved hab.
    resolved: list[dict[str, Any]] = []
    for entry in entries:
        # A malformed (non-mapping) entry passes through unchanged, as before the hab
        # fill; callers skip it and validate reports it.
        if not isinstance(entry, dict):
            resolved.append(entry)
            continue
        hab = _hab_as_written(entry)
        if hab is not None and entry.get("hab") is None:
            entry = {**entry, "hab": hab}
        resolved.append(entry)
    return resolved
