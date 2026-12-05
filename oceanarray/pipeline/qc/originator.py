"""Originator QC flags translated to oceanarray's flag table by meaning.

A sample's number finds its word in ``flag_meanings``, and the word, looked up in
:mod:`oceanarray.originator_flags`, gives our flag; an unknown word is 0, with a warning.
"""

from __future__ import annotations

import json
import logging
from typing import Any

import numpy as np
import xarray as xr

from oceanarray import _deprecated
from oceanarray.config import parameters as params
from oceanarray.originator_flags import MAPPED_SUFFIX, flag_translation

log = logging.getLogger(__name__)


# An unlisted number or an unknown or unmapped word is 0 (unknown), so mask_flags never
# acts on a meaning we do not know; one WARNING gives the counts. Two originators using 3
# for different things are never confused.
def _translate(
    flag_var: xr.DataArray, *, label: str = ""
) -> tuple[np.ndarray, list[tuple[int, str, int | None]], dict[int, int]]:
    """Translate an originator flag variable to our flags; return ``(flags, entries, counts)``."""
    raw = np.asarray(flag_var.values)
    entries = flag_translation(flag_var)
    lut = {num: ours for num, _, ours in entries if ours is not None}
    out = np.zeros(raw.shape, dtype=np.int8)
    numbers, n = np.unique(raw, return_counts=True)
    counts = {int(k): int(c) for k, c in zip(numbers, n, strict=True)}
    unknown: dict[int, int] = {}
    for num, c in counts.items():
        if num in lut:
            out[raw == num] = lut[num]
        else:
            unknown[num] = c
    if unknown:
        words = {num: word for num, word, _ in entries}
        detail = ", ".join(
            f"{num} {words.get(num, '(not in flag_values)')}: {c}"
            for num, c in sorted(unknown.items())
        )
        why = "" if entries else " (flag_values and flag_meanings missing or unpaired)"
        log.warning(
            f"  {label}: originator flags with no known meaning{why}, written 0 "
            f"(unknown): {detail}"
        )
    return out, entries, counts


def _entries_text(entries: list[tuple[int, str, int | None]]) -> str:
    """Return a dictionary as text, ``"3 appears_probably_bad -> 3; ..."``, or ``"none"``."""
    if not entries:
        return "none"
    return "; ".join(
        f"{num} {word} -> {ours if ours is not None else '0 (unknown word)'}"
        for num, word, ours in entries
    )


def _add_mapped(ds: xr.Dataset, *, label: str = "") -> tuple[xr.Dataset, str | None]:
    """Write ``<var>_qc_originator_mapped`` beside every ``<var>_qc_originator``; return *ds* and the history note."""
    found = [v for v in ds.data_vars if str(v).endswith("_qc_originator")]
    if not found:
        ds.attrs["originator_flag_meanings"] = "none"
        return ds, None
    lines: list[str] = []
    for name in found:
        src = ds[name]
        var = str(name).removesuffix("_qc_originator")
        flags, entries, counts = _translate(src, label=f"{label} {var}".strip())
        lut = {num: ours for num, _, ours in entries}
        attrs: dict[str, Any] = {
            "long_name": f"originator QC flag for {var}, in oceanarray's flag table",
            "flag_values": params.QC_FLAG_VALUES_I8,
            "flag_meanings": params.QC_FLAG_MEANINGS,
            "conventions": params.QC_CONVENTION,
            "originator_flag_meanings": str(src.attrs.get("flag_meanings", "")),
            "flag_translation": _entries_text(entries),
            "flag_translation_counts": json.dumps(
                {str(k): v for k, v in sorted(counts.items())}
            ),
        }
        if 5 in flags:
            attrs["comment"] = params.QC_FLAG_5_COMMENT
        for key in ("originator_flag_variable", "flag_meanings_source"):
            if key in src.attrs:
                attrs[key] = src.attrs[key]
        ds[f"{var}{MAPPED_SUFFIX}"] = xr.Variable(src.dims, flags, attrs=attrs)
        lines.append(
            f"{var}: "
            + ", ".join(
                f"{num}->{lut.get(num) if lut.get(num) is not None else 0} ({c})"
                for num, c in sorted(counts.items())
            )
        )
    note = "originator flags translated by meaning, originator->ours (samples): " + (
        " | ".join(lines)
    )
    return ds, note


#: Released names now private or renamed: each still imports, warning, until 0.8.0.
__getattr__ = _deprecated.moved_names(
    __name__,
    {
        "translate": lambda: _translate,
        "add_mapped": lambda: _add_mapped,
        "entries_text": lambda: _entries_text,
        "dictionary": lambda: flag_translation,
    },
)
