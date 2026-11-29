"""The ``history`` attribute: one timestamped entry per event, in one form.

Everything appends through :func:`append_history`, so the format lives in one place.
"""

import datetime

import xarray as xr


def history_stamp() -> str:
    """Return the current UTC time as the package's ``history`` timestamp.

    Returns
    -------
    str
        ``YYYY-mm-ddTHH:MMZ``.
    """
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%MZ")


#: Separates the entries of ``history``; a note never contains it.
HISTORY_SEPARATOR = "; "


def clean_history_note(note: str) -> str:
    """Return *note* without the entry separator, so it reads back as one entry.

    ``history`` is split on ``"; "`` when read back; join events of one entry with ``" | "``.

    Parameters
    ----------
    note : str
        The event text.

    Returns
    -------
    str
        *note* with every ``"; "`` replaced by ``", "``, stripped.
    """
    return str(note).replace(HISTORY_SEPARATOR, ", ").strip()


def append_history(ds: xr.Dataset, note: str) -> None:
    """Append a timestamped *note* to ``ds.attrs['history']`` in place, ``"; "``-separated.

    A ``"; "`` inside *note* is cleaned (:func:`clean_history_note`) so it reads back whole.

    Parameters
    ----------
    ds : xarray.Dataset
        The dataset whose ``history`` attribute is extended.
    note : str
        The event text, timestamped and appended.
    """
    entry = f"{history_stamp()}: {clean_history_note(note)}"
    existing = ds.attrs.get("history", "")
    ds.attrs["history"] = f"{existing}{HISTORY_SEPARATOR}{entry}" if existing else entry
