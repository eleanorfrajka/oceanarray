"""Validation of mooring YAMLs: keys, instrument names, depths, serials and clock corrections.

The ``instrument`` field names the raw/processed subfolder: ``microcat``, ``sbe56``,
``sbe16``, ``rbrsolo``, ``rbrduet``, ``seapoint``, ``aquadopp``, ``currentmeter``,
``thermistor``, ``adcp`` or ``tr1050`` (not a model name such as ``sbe37`` or
``nortek``).

Clock corrections (stage 2) are seconds added to instrument time, positive when the
clock was slow:

- ``clock_offset`` at deployment ramps linearly to the correction at recovery;
- at recovery the ``computer_clock_at_recovery`` / ``instrument_clock_at_recovery``
  pair (computer − instrument) is preferred over ``clock_drift_seconds``; a pair read
  as ``unknown`` or empty falls back to it, and with no drift is a WARNING (not
  corrected);
- a recovery correction far from the other instruments'
  (``parameters.CLOCK_DRIFT_OUTLIER_SECONDS``) is a WARNING;
- the uncorrected time is kept as ``time_orig``.

See :doc:`/yaml_configuration`.
"""

import re
from typing import Any

import numpy as np

from oceanarray import paths
from oceanarray.config import parameters as params
from oceanarray.exceptions import ValidationIssue
from oceanarray.mooring.instruments import (
    FROM_HAB,
    _as_metres,
    _hab_as_written,
    clock_seconds,
    is_missing_clock_reading,
    parse_clock_reading,
    resolve_clock_correction,
    resolve_hab,
    resolve_nominal_depth,
)

# ``is_missing_clock_reading`` is re-exported here (imported above): the clock
# vocabulary lives in ``oceanarray.mooring.instruments`` with the resolver, but callers still
# import it from validation.


def _recovery_correction(entry: dict[str, Any]) -> float | None:
    """Return the clock correction stage 2 applies at recovery (s), or None if there is none."""
    correction = resolve_clock_correction(entry)
    if correction.source in ("recovery readings", "clock_drift_seconds"):
        return correction.seconds
    return None


def _drift_outliers(entries: list) -> list["ValidationIssue"]:
    """Return a WARNING per instrument whose recovery correction is far from the others'."""
    found = [
        (e.get("serial", "?"), c)
        for e in entries
        if isinstance(e, dict) and (c := _recovery_correction(e)) is not None
    ]
    if len(found) < 3:
        return []
    out = []
    for k, (serial, value) in enumerate(found):
        others = float(np.median([c for j, (_, c) in enumerate(found) if j != k]))
        if abs(value - others) > params.CLOCK_DRIFT_OUTLIER_SECONDS:
            out.append(
                ValidationIssue(
                    "WARNING",
                    f"[serial {serial}] clock correction at recovery {value:+.0f} s is "
                    f"{abs(value - others):.0f} s from the median of the other "
                    f"instruments ({others:+.0f} s); check the recovery logsheet",
                )
            )
    return out


# Instrument-type validity is single-sourced from ``parameters.KNOWN_INSTRUMENT_TYPES``
# (derived from ``INSTRUMENT_FILE_TYPES``).  This keeps ``oceanarray list`` and
# ``oceanarray validate`` in agreement; add new instrument types there, not here.

KNOWN_ALIASES: dict[str, str] = {
    "sbe37": "microcat",
    "nortek": "aquadopp",
}

# Valid ``file_type:`` values are single-sourced from ``parameters.ALL_FILE_TYPES``
# (union of ``INSTRUMENT_FILE_TYPES`` readers and ``EXTRA_FILE_TYPES``).  Add new
# file types there, not here — this keeps ``validate`` and stage1 in agreement.
VALID_FILE_TYPES = params.ALL_FILE_TYPES

UNSUPPORTED_FILE_TYPES: dict[str, str] = {}

# Only what cannot be processed without is required; the deployment window is
# recommended (Stage 2 can detect it from the records) — see RECOMMENDED_MOORING_KEYS.
REQUIRED_MOORING_KEYS = ["name", "waterdepth"]
RECOMMENDED_MOORING_KEYS = ["deployment_time", "recovery_time"]

# Safe serials reserved because a per-instrument report named for them would
# overwrite a mooring page: ``{mooring}_stack_report.html`` / ``_grid_report.html``.
# ``summary`` is NOT reserved — the summary page is ``{mooring}_report.html``, so a
# ``summary`` serial writes a distinct ``{mooring}_summary_report.html`` and collides
# with nothing (the nav current-key clash is already handled in ``reports/_navs.py``).
_RESERVED_SERIALS = frozenset({"stack", "grid"})


def check_depth_key(
    entry: dict[str, Any], waterdepth: Any = None
) -> list[ValidationIssue]:
    """Return the issues with an instrument entry's depth keys.

    - Depth is positive down, so a negative ``nominal_depth`` is an ERROR.
    - ``depth:`` (written by moordiag's enrich) is never read: one that no longer
      matches ``-(waterdepth - hab)``, or has no hab to check it against, is a WARNING.
    - A ``nominal_depth`` that differs from ``waterdepth - hab`` is a WARNING; the hab
      wins (see :func:`~oceanarray.mooring.instruments.resolve_nominal_depth`).
    - Differences up to ``parameters.NOMINAL_DEPTH_TOLERANCE_M`` (1 m) are ignored.

    Parameters
    ----------
    entry : dict
        One instrument entry of the mooring YAML.
    waterdepth : float or None, optional
        The mooring's water depth (m).

    Returns
    -------
    list of ValidationIssue
        Empty when the depth keys agree with the hab.
    """
    nominal = _as_metres(entry.get("nominal_depth"))
    if nominal is not None and nominal < 0:
        return [
            ValidationIssue(
                "ERROR",
                f"nominal_depth {nominal:g} is negative; depth is positive down (m)",
            )
        ]
    depth, source = resolve_nominal_depth(entry, waterdepth)
    issues = (
        [] if "depth" not in entry else _check_enrich_depth(entry, waterdepth, depth)
    )
    if (
        source == FROM_HAB
        and nominal is not None
        and abs(nominal - depth) > params.NOMINAL_DEPTH_TOLERANCE_M
    ):
        issues.append(
            ValidationIssue(
                "WARNING",
                f"nominal_depth {nominal:g} differs from waterdepth - hab = {depth:g}; "
                "the hab is used",
            )
        )
    return issues


def _check_enrich_depth(
    entry: dict[str, Any], waterdepth: Any, depth: float | None
) -> list[ValidationIssue]:
    """Return the WARNING for an entry's ``depth:`` that is not ``-(waterdepth - hab)``."""
    has_hab = resolve_hab(entry) is not None
    if depth is not None and has_hab:
        given = _as_metres(entry["depth"])
        if given is not None and abs(given + depth) <= params.NOMINAL_DEPTH_TOLERANCE_M:
            return []
        message = (
            f"depth {entry['depth']} is stale: -(waterdepth - hab) is {-depth:g}; "
            "depth is not read (rerun enrich, or remove the line)"
        )
    elif has_hab:
        message = (
            f"depth is not read, and cannot be checked: waterdepth {waterdepth!r} "
            "is not a number"
        )
    else:
        message = (
            "depth is not read; give hab (m above the seabed) or nominal_depth "
            "(m, positive down)"
        )
    return [ValidationIssue("WARNING", message)]


def _check_serials(entries: list[dict]) -> list[ValidationIssue]:
    """Return ERRORs for missing, reserved or duplicate (by ``safe_serial``) serials."""
    issues: list[ValidationIssue] = []
    by_safe: dict[str, list[tuple[str, str]]] = {}
    for i, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue
        raw = entry.get("serial")
        label = f"[serial {raw}]" if raw is not None else f"[instrument index {i}]"
        safe = paths.safe_serial(raw) if raw is not None else ""
        if not safe:
            why = (
                "missing" if raw is None else f"{raw!r}, which is empty after stripping"
            )
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{label} serial is {why} — every instrument needs a unique, "
                    f"filename-safe serial.",
                )
            )
            continue
        if safe.lower() in _RESERVED_SERIALS:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{label} serial {safe!r} is reserved — it would overwrite the "
                    f"mooring's {{mooring}}_{safe}_report.html page. Rename it.",
                )
            )
        # Key on the lower-cased serial: output filenames collide on a
        # case-insensitive filesystem (macOS, Windows), so `Alpha` and `alpha`
        # are a collision there even though they are distinct strings.
        by_safe.setdefault(safe.lower(), []).append(
            (label, str(entry.get("instrument") or "unknown").lower())
        )
    for safe, group in by_safe.items():
        if len(group) > 1:
            labels = ", ".join(lbl for lbl, _ in group)
            types = [t for _, t in group]
            stage_too = len(set(types)) < len(types)
            what = (
                "stage NetCDF files AND report pages"
                if stage_too
                else "per-instrument report pages"
            )
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"Serial {safe!r} is used by {len(group)} instruments ({labels}) — "
                    f"their {what} would collide and silently overwrite. Serials must be "
                    f"unique within a mooring (the `*` marker is ignored for this check).",
                )
            )
    return issues


def _check_name(
    yaml_name: object, dir_name: str | None, file_stem: str | None
) -> list[ValidationIssue]:
    """Return a WARNING per folder or file name that differs from ``name:``."""
    if not isinstance(yaml_name, str):
        return []
    issues = []
    # A mooring found by name with --proc-dir is read from <proc_dir>/<name>/.
    if dir_name is not None and yaml_name != dir_name:
        issues.append(
            ValidationIssue(
                "WARNING",
                f"directory '{dir_name}' differs from 'name: {yaml_name}' (compared "
                f"case-sensitively); a mooring found by name with --proc-dir is read "
                f"from the folder '{yaml_name}'.",
            )
        )
    # A mooring found by name is read from <name>.mooring.yaml (often a copy not
    # yet edited); its outputs are named from name:.
    if file_stem is not None and yaml_name != file_stem:
        issues.append(
            ValidationIssue(
                "WARNING",
                f"file '{file_stem}.mooring.yaml' holds 'name: {yaml_name}'; outputs "
                f"are named from 'name:', so make the two identical.",
            )
        )
    return issues


def _validate_mooring(  # noqa: C901
    data: object, *, dir_name: str | None = None, file_stem: str | None = None
) -> list[ValidationIssue]:
    """Validate a parsed mooring configuration mapping."""
    issues: list[ValidationIssue] = []

    if not isinstance(data, dict):
        return [ValidationIssue("ERROR", "YAML root must be a mapping")]

    # Check required mooring-level keys. Only what cannot be processed without is
    # required (``name`` builds every filename; ``waterdepth`` is in no record).
    for key in REQUIRED_MOORING_KEYS:
        if key not in data:
            issues.append(ValidationIssue("ERROR", f"Missing required key: '{key}'"))
    # A non-numeric or blank waterdepth (the init template, "unknown") is left to
    # the depth-key WARNING; only a number at or below zero is wrong here.
    v = _as_metres(data.get("waterdepth"))
    if v is not None and v <= 0:
        issues.append(
            ValidationIssue(
                "ERROR",
                f"waterdepth: {data['waterdepth']!r} must be greater than 0 m.",
            )
        )

    # The deployment window is recommended, not required: Stage 2 can detect each
    # instrument's in-water interval from the records and write the union, so an
    # absent declared window is a WARNING (the detected window is recorded with
    # ``deployment_window_source``), never an ERROR.
    for key in RECOMMENDED_MOORING_KEYS:
        if key not in data:
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"No '{key}' — Stage 2 will use the window detected from the "
                    f"records (recorded as deployment_window_source='detected').",
                )
            )

    # A raw-data root in the mooring YAML is a run-time fact, not part of the
    # mooring; it belongs to raw_dir / --raw-dir.
    if "directory" in data:
        issues.append(
            ValidationIssue(
                "ERROR",
                "directory is not read; remove it and pass the raw-data root as "
                "raw_dir (--raw-dir).",
            )
        )

    issues.extend(_check_name(data.get("name"), dir_name, file_stem))

    # Validate instrument list (supports both 'clamp' and legacy 'instruments').
    # Also validate inline hardware entries that carry instrument data.
    instrument_list = data.get("clamp", data.get("instruments", []))
    inline_list = data.get("inline", [])
    inline_instruments = [
        e
        for e in inline_list
        if isinstance(e, dict)
        and "instrument" in e
        and (e.get("filename") or e.get("skip"))
    ]
    combined_list = list(instrument_list) + inline_instruments

    if not combined_list:
        issues.append(
            ValidationIssue(
                "WARNING",
                "No instruments found under 'clamp', 'instruments', or 'inline'",
            )
        )
        return issues

    for i, entry in enumerate(combined_list):
        if not isinstance(entry, dict):
            continue

        serial = entry.get("serial", f"index {i}")
        prefix = f"[serial {serial}]"

        instrument = entry.get("instrument")
        file_type = entry.get("file_type")
        filename = entry.get("filename")

        serial_str = str(serial)
        illegal = set(re.findall(r"[^\w\-]", serial_str))
        if illegal == {"*"}:
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} serial='{serial_str}' carries a `*` marker — it is kept in the "
                    f"mooring diagram and stripped from filenames and nav labels (as today).",
                )
            )
        elif illegal:
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} serial='{serial_str}' contains characters illegal in filenames "
                    f"(e.g. '*') — they will be stripped automatically when constructing output filenames",
                )
            )

        # Fragile serial parsing for inline instruments with compound serials.
        # extract_inline_instruments splits on the first comma and uses the first
        # token as the instrument serial.  Warn so operators can verify the ordering.
        if (
            entry.get("source") == "inline" or entry in inline_instruments
        ) and "," in serial_str:
            parts = [p.strip() for p in serial_str.split(",")]
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} inline serial='{serial_str}' contains a comma — "
                    f"the first token '{parts[0]}' will be used as the instrument serial "
                    f"and '{', '.join(parts[1:])}' stored as beacon_id.  "
                    f"Confirm the instrument serial comes first.",
                )
            )

        if instrument is None:
            issues.append(
                ValidationIssue("WARNING", f"{prefix} Missing 'instrument' field")
            )
        elif instrument in KNOWN_ALIASES:
            correct = KNOWN_ALIASES[instrument]
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} instrument='{instrument}' is deprecated — use '{correct}' instead",
                )
            )
        elif not params.is_known_instrument_type(instrument):
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} instrument='{instrument}' is not in the known list: "
                    f"{', '.join(sorted(params.KNOWN_INSTRUMENT_TYPES))}",
                )
            )

        if (
            file_type is not None
            and file_type not in VALID_FILE_TYPES
            and file_type != "TBD"
        ):
            if file_type in params.DEPRECATED_FILE_TYPE_ALIASES:
                canonical = params.DEPRECATED_FILE_TYPE_ALIASES[file_type]
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        f"{prefix} file_type='{file_type}' is deprecated — use "
                        f"'{canonical}' instead (it is remapped automatically for now)",
                    )
                )
            elif file_type in UNSUPPORTED_FILE_TYPES:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        f"{prefix} file_type='{file_type}' is not supported: {UNSUPPORTED_FILE_TYPES[file_type]}",
                    )
                )
            else:
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        f"{prefix} file_type='{file_type}' is not recognised. "
                        f"Known types: {', '.join(sorted(VALID_FILE_TYPES))}",
                    )
                )

        if filename and not file_type:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} has 'filename' but no 'file_type'",
                )
            )

        if not filename and not entry.get("skip"):
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} instrument='{instrument}' has no 'filename' — not yet staged for processing",
                )
            )

        if "stack" in entry and not isinstance(entry["stack"], bool):
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} stack={entry['stack']!r} must be true or false",
                )
            )

        if filename and any(c in str(filename) for c in "*?["):
            ok = (
                str(instrument).lower() == "adcp"
                and entry.get("file_type") == "rodb"
                and re.fullmatch(r"[^*?\[]*_bin\*\.edt", str(filename))
            )
            if not ok:
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        f"{prefix} filename {filename!r}: a wildcard is only for an "
                        "ADCP's RODB per-bin files, as <name>_bin*.edt",
                    )
                )

        if (
            str(instrument).lower() == "adcp"
            and not entry.get("skip")
            and str(entry.get("orientation", "")).lower() not in ("up", "down")
        ):
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} instrument='{instrument}' needs orientation: up or down "
                    f"(got {entry.get('orientation')!r}); it is never assumed",
                )
            )

        angle = entry.get("beam_angle_deg")
        if angle is not None and not (
            isinstance(angle, int | float)
            and not isinstance(angle, bool)
            and 0 < angle < 90
        ):
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} beam_angle_deg {angle!r}: expected degrees from the "
                    "instrument axis, between 0 and 90",
                )
            )

        # A stacked entry needs a height above bottom to be placed as a level. hab is
        # filled from hab_bottom (down) / hab_top (up) by orientation; if that resolves
        # to nothing the stack omits the instrument. An entry with no filename is already
        # flagged above as not yet staged.
        if (
            filename
            and not entry.get("skip")
            and entry.get("stack", True) is not False
            and _hab_as_written(entry) is None
        ):
            orientation = str(entry.get("orientation", "") or "").lower()
            if orientation:
                needed = "hab_top" if orientation in ("up", "upward") else "hab_bottom"
                issues.append(
                    ValidationIssue(
                        "ERROR",
                        f"{prefix} instrument='{instrument}' is '{orientation}'-looking "
                        f"but has no '{needed}' (nor 'hab') — the stack cannot place it.",
                    )
                )
            else:
                issues.append(
                    ValidationIssue(
                        "WARNING",
                        f"{prefix} instrument='{instrument}' has no 'hab' — the stack "
                        f"will omit it; set hab, or stack: false",
                    )
                )

        issues.extend(
            issue._replace(message=f"{prefix} {issue.message}")
            for issue in check_depth_key(entry, data.get("waterdepth"))
        )

        # Clock correction field checks
        has_comp = "computer_clock_at_recovery" in entry
        has_inst = "instrument_clock_at_recovery" in entry
        if has_comp != has_inst:
            issues.append(
                ValidationIssue(
                    "ERROR",
                    f"{prefix} computer_clock_at_recovery and instrument_clock_at_recovery "
                    f"must both be present or both absent",
                )
            )
        elif (
            has_comp
            and has_inst
            and any(
                is_missing_clock_reading(entry[k])
                for k in ("computer_clock_at_recovery", "instrument_clock_at_recovery")
            )
        ):
            fallback = (
                "; clock_drift_seconds is used instead"
                if entry.get("clock_drift_seconds") not in (None, "")
                else ": drift not corrected"
            )
            issues.append(
                ValidationIssue(
                    "WARNING",
                    f"{prefix} no clock reading at recovery "
                    f"(computer {entry['computer_clock_at_recovery']!r}, instrument "
                    f"{entry['instrument_clock_at_recovery']!r}){fallback}",
                )
            )
        elif has_comp and has_inst:
            comp_t = parse_clock_reading(entry["computer_clock_at_recovery"])
            inst_t = parse_clock_reading(entry["instrument_clock_at_recovery"])
            for ts_key, parsed in (
                ("computer_clock_at_recovery", comp_t),
                ("instrument_clock_at_recovery", inst_t),
            ):
                if parsed is None:
                    issues.append(
                        ValidationIssue(
                            "ERROR",
                            f"{prefix} {ts_key}='{entry[ts_key]}' is not a valid timestamp",
                        )
                    )
            if (
                "clock_drift_seconds" in entry
                and comp_t is not None
                and inst_t is not None
            ):
                try:
                    stated_drift = float(entry["clock_drift_seconds"])
                except (TypeError, ValueError):
                    stated_drift = None
                if stated_drift is not None:
                    # The same correction stage 2 applies (time-only readings normalised
                    # modulo 24 h), so a pair straddling midnight is not a false conflict.
                    computed_drift = resolve_clock_correction(
                        {
                            k: entry[k]
                            for k in (
                                "computer_clock_at_recovery",
                                "instrument_clock_at_recovery",
                            )
                        }
                    ).seconds
                    if abs(computed_drift - stated_drift) > 1.0:
                        issues.append(
                            ValidationIssue(
                                "ERROR",
                                f"{prefix} clock_drift_seconds={stated_drift:.1f}s conflicts with "
                                f"timestamp pair (computed drift={computed_drift:+.1f}s); "
                                f"remove clock_drift_seconds or correct the timestamps",
                            )
                        )
                    else:
                        issues.append(
                            ValidationIssue(
                                "WARNING",
                                f"{prefix} both clock_drift_seconds and timestamp pair are present; "
                                f"timestamp pair will be used (they agree to <1 s)",
                            )
                        )

        # clock_offset and clock_drift_seconds must be a finite number of seconds.
        # clock_seconds raises MooringError (a ValueError) naming the key and serial;
        # config cannot import exceptions (same layer), so catch it as ValueError.
        for num_key in ("clock_offset", "clock_drift_seconds"):
            try:
                clock_seconds(entry, num_key)
            except ValueError as exc:
                issues.append(ValidationIssue("ERROR", str(exc)))

    issues.extend(_drift_outliers(combined_list))
    issues.extend(_check_serials(combined_list))
    return issues
