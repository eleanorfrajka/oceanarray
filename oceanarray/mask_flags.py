"""Mask flags: which flag values are hidden, per variable (``"default"``, a name, ``"velocity"``).

Parsed, resolved and recorded here; applied to data in :mod:`oceanarray.pipeline.masking`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping

import numpy as np

from oceanarray import _deprecated
from oceanarray.config import parameters as params
from oceanarray.originator_flags import MAPPED_SUFFIX

#: The velocity variables: one ``mask_flags`` key, ``velocity``, sets the flags
#: masked in all of them (by ``velocity_flag``, the ADCP seabed, percent-good and
#: error-velocity flags, and each component's own flags).
VELOCITY_GROUP: frozenset[str] = frozenset(
    {
        "east_velocity",
        "north_velocity",
        "up_velocity",
        "current_speed",
        "current_direction",
    }
)

#: The variables whose flags the stack carries, the pages count and the flag strip
#: draws: one list, so a flag the stack carries is never left off the page.
FLAGGED_VARIABLES: tuple[str, ...] = (
    "temperature",
    "salinity",
    "conductivity",
    "pressure",
    "east_velocity",
    "north_velocity",
    "up_velocity",
    "current_speed",
    "current_direction",
    "dissolved_oxygen",
    "turbidity",
)

#: The ADCP flags that mask the velocity group, as well as ``velocity_flag``.
ADCP_VELOCITY_QC: tuple[str, ...] = (
    "seabed_qc",
    "percent_good_qc",
    "error_velocity_qc",
)

#: The attribute in which a stack (or Stack cat) records its mask flags.
STACK_ATTR = "stack_mask_flags"

#: Names the flag sets the mask flags apply to, recorded beside them.
FLAG_SOURCES = f"<var>_qc (oceanarray), <var>{MAPPED_SUFFIX} (originator)"

MaskFlags = dict[str, tuple[int, ...]]


def _flag_list(key: str, flags: object) -> tuple[int, ...]:
    """Return *flags* as a sorted tuple of our flag values, or raise ValueError."""
    if isinstance(flags, int) and not isinstance(flags, bool):
        flags = (flags,)
    if isinstance(flags, str) or not isinstance(flags, Iterable):
        raise ValueError(
            f"mask_flags {key!r}: expected a list of flag values, got {flags!r}"
        )
    out = []
    for flag in flags:
        if (
            isinstance(flag, bool)
            or not isinstance(flag, int | np.integer)
            or int(flag) not in params.QC_FLAG_VALUES
        ):
            raise ValueError(
                f"mask_flags {key!r}: {flag!r} is not a flag value "
                f"({', '.join(map(str, params.QC_FLAG_VALUES))})"
            )
        out.append(int(flag))
    return tuple(sorted(set(out)))


def resolve_mask_flags(
    mask_flags: Iterable[int] | Mapping[str, Iterable[int]] | None = None,
) -> MaskFlags:
    """Return mask flags: a default and per-variable exceptions.

    Parameters
    ----------
    mask_flags : iterable of int, or Mapping of str to iterable of int, or None
        ``None`` for the default (``parameters.MASK_FLAGS``: 4); a list of flags for
        every variable; or a mapping with an optional ``"default"`` and one key per
        exception: a variable name or ``"velocity"`` for the velocity group
        (:data:`VELOCITY_GROUP`).

    Returns
    -------
    dict of str to tuple of int
        Always holds ``"default"``; the other keys as given.

    Raises
    ------
    ValueError
        An unknown key (or a member of the velocity group named on its own), or a
        value that is not a list of flag values.
    """
    out = {"default": tuple(params.MASK_FLAGS)}
    if mask_flags is None:
        return out
    given = (
        dict(mask_flags) if isinstance(mask_flags, Mapping) else {"default": mask_flags}
    )
    known = (set(params.VARIABLES) - VELOCITY_GROUP) | {"default", "velocity"}
    for key, flags in given.items():
        if key in VELOCITY_GROUP:
            raise ValueError(
                f"mask_flags {key!r}: the velocity variables share one key, 'velocity'"
            )
        if key not in known:
            raise ValueError(
                f"mask_flags {key!r} is not a variable; expected 'default', "
                "'velocity' or a variable name (e.g. 'temperature', 'dissolved_oxygen')"
            )
        out[key] = _flag_list(key, flags)
    return out


def flags_for(mask_flags: Mapping[str, tuple[int, ...]], var: str) -> tuple[int, ...]:
    """Return the flags *mask_flags* hides for variable *var*.

    Parameters
    ----------
    mask_flags : Mapping
        From :func:`resolve_mask_flags`.
    var : str
        A variable name.

    Returns
    -------
    tuple of int
        The variable's own entry (``velocity`` for the velocity group), else the
        default.
    """
    key = "velocity" if var in VELOCITY_GROUP else var
    return tuple(mask_flags.get(key, mask_flags["default"]))


def to_json(mask_flags: Mapping[str, tuple[int, ...]]) -> str:
    """Return *mask_flags* as the JSON a file records (``{"default": [4], ...}``).

    Parameters
    ----------
    mask_flags : Mapping
        From :func:`resolve_mask_flags`.

    Returns
    -------
    str
        Keys in the order given, flag lists sorted.
    """
    return json.dumps({k: list(v) for k, v in mask_flags.items()})


def mask_flags_text(
    mask_flags: Mapping[str, tuple[int, ...]], *, table: bool = False
) -> str:
    """Return mask flags in words.

    Parameters
    ----------
    mask_flags : Mapping
        From :func:`resolve_mask_flags`.
    table : bool, optional
        The report's settings form, ``"4; velocity 3, 4"``, instead of the
        history's ``"4 (velocity 3, 4)"`` (which also spells keys with spaces).

    Returns
    -------
    str
    """

    def flags_text(flags: tuple[int, ...]) -> str:
        return ", ".join(map(str, flags)) or "none"

    default = flags_text(mask_flags["default"])
    others = [
        f"{key if table else key.replace('_', ' ')} {flags_text(flags)}"
        for key, flags in mask_flags.items()
        if key != "default"
    ]
    if table:
        return "; ".join([default, *others])
    return f"{default} ({', '.join(others)})" if others else default


def from_attrs(attrs: Mapping[str, object], key: str = STACK_ATTR) -> MaskFlags:
    """Return the mask flags a file records, or the default when it records none.

    Parameters
    ----------
    attrs : Mapping
        The file's global attributes.
    key : str, optional
        The attribute (``stack_mask_flags``, or ``grid_mask_flags`` on a grid).

    Returns
    -------
    dict of str to tuple of int
        The recorded mask flags; the default for a file written before they were
        recorded.
    """
    text = attrs.get(key)
    if not text:
        return resolve_mask_flags(None)
    return resolve_mask_flags(json.loads(str(text)))


def resolve_grid_mask_flags(
    stack_flags: Mapping[str, tuple[int, ...]],
    grid_flags: Mapping[str, tuple[int, ...]] | None,
) -> MaskFlags:
    """Return the grid's mask flags: the call's, else the stack's.

    Parameters
    ----------
    stack_flags : Mapping
        The stack's recorded mask flags.
    grid_flags : Mapping or None
        The grid's own mask flags, or None to use the stack's.

    Returns
    -------
    dict of str to tuple of int
        The grid's mask flags.

    Raises
    ------
    ValueError
        When *grid_flags* would grid a value the stack's pages hide: the grid can
        only add flags.
    """
    if grid_flags is None:
        return dict(stack_flags)
    keys = ["default", *[k for k in (*stack_flags, *grid_flags) if k != "default"]]
    out: MaskFlags = {}
    for key in dict.fromkeys(keys):
        want = set(flags_for(grid_flags, key))
        have = set(flags_for(stack_flags, key))
        if not have <= want:
            raise ValueError(
                f"mask_flags {key!r}: the grid's {sorted(want)} would grid values "
                f"flagged {sorted(have - want)} that the stack's mask flags hide "
                f"({sorted(have)}); the grid can only add flags"
            )
        out[key] = tuple(sorted(want))
    return out


def add_mask_flags(
    stack_flags: Mapping[str, tuple[int, ...]], extra: Mapping[str, tuple[int, ...]]
) -> MaskFlags:
    """Return *stack_flags* with what *extra* adds, key by key (never fewer flags).

    Parameters
    ----------
    stack_flags : Mapping
        The stack's mask flags.
    extra : Mapping
        Flags to add (e.g. the mooring YAML's ``grid: mask_flags``).

    Returns
    -------
    dict of str to tuple of int
        For every key in either: the flags of both.
    """
    keys = ["default", *[k for k in (*stack_flags, *extra) if k != "default"]]
    return {
        key: tuple(
            sorted(
                set(flags_for(stack_flags, key))
                | set(flags_for({"default": (), **extra}, key))
            )
        )
        for key in dict.fromkeys(keys)
    }


def resolve_stack_mask_flags(
    mooring_dict: Mapping[str, object] | None = None,
    given: Iterable[int] | Mapping[str, Iterable[int]] | None = None,
    *,
    mooring: Mapping[str, object] | None = None,
) -> MaskFlags:
    """Return the stack's mask flags: the call, else ``stack: mask_flags``, else the default.

    Parameters
    ----------
    mooring_dict : Mapping
        The loaded mooring YAML.
    given : iterable of int, or Mapping, optional
        The mask flags the caller (or ``--mask-flags``) gave.
    mooring : Mapping, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    dict of str to tuple of int
        The resolved mask flags.

    Raises
    ------
    ValueError
        When the chosen value is not valid mask flags.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mask_flags.resolve_stack_mask_flags(mooring=)",
        mooring_dict,
        mooring,
        required="mooring_dict",
    )
    if given is not None:
        return resolve_mask_flags(given)
    block = mooring_dict.get("stack") or {}
    value = block.get("mask_flags") if isinstance(block, Mapping) else None
    return resolve_mask_flags(value)
