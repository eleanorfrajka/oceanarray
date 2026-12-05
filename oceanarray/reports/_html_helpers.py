"""Utility functions, QC constants, base64 helpers, and NC metadata readers.

Nothing here imports matplotlib — these are pure Python / numpy / xarray helpers
used by both _plots.py and _mooring.py.
"""

from __future__ import annotations

import base64
import re
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from oceanarray import paths
from oceanarray.paths import PathLike

from ._vendored.page_model import Panel

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


#: What every page says when a file records no processing history.
NO_HISTORY = "No processing history recorded in the file attributes."


def make_fig_panel(
    captions: Mapping[str, str],
) -> Callable[[str, str, str | None], Panel]:
    """Return a figure-panel factory for a dict-context page, bound to *captions*.

    The mooring and instrument pages build bare-``.fig`` panels that read a
    pre-built base64 image from the dict context by *fig_key*; they differ only
    in which caption dict they consult, so this binds that dict once.  *slot*
    must match the width the figure's adapter renders at (``render_slot``): a
    half-width adapter carries ``slot="half"``; a bare ``None`` is a full-width
    ``.fig``.  (The stack page uses a dataclass context, not a dict, so it keeps
    its own builder.)
    """

    def fig_panel(pid: str, fig_key: str, slot: str | None = None) -> Panel:
        return Panel(
            pid,
            render=lambda c, _k=fig_key: c.get(_k),
            slot=slot,
            caption=captions.get(pid),
            applies_to=lambda c, _k=fig_key: bool(c.get(_k)),
        )

    return fig_panel


def _parse_dt(s: str | None) -> datetime | None:
    """Parse clock timestamp: HH:MM:SS, YYYYMMDDTHH:MM:SS, or standard ISO."""
    if not s:
        return None
    s = str(s).strip().replace("Z", "+00:00").replace(" UTC", "")
    if re.match(r"^\d{2}:\d{2}:\d{2}", s) and "T" not in s:
        s = f"2000-01-01T{s}"
    m = re.match(r"^(\d{4})(\d{2})(\d{2})T(\d{2}:\d{2}:\d{2}.*)$", s)
    if m:
        s = f"{m.group(1)}-{m.group(2)}-{m.group(3)}T{m.group(4)}"
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        return None


def _format_dt(dt: datetime | None, fmt: str = "%Y-%m-%d %H:%M UTC") -> str:
    return dt.strftime(fmt) if dt else "—"


#: Anchor of the "Mooring description" section on a deployment page.
DESCRIPTION_ANCHOR = "description"


def description_links(ctx: Mapping[str, Any]) -> list[tuple[str, str]]:
    """Return the link from a stack or grid page to its mooring YAML.

    Parameters
    ----------
    ctx : mapping
        The deployment page context: ``mooring_name`` and ``yaml_text`` (the
        mooring YAML shown in the deployment page's "Mooring description"
        section).

    Returns
    -------
    list of (str, str)
        One ``(mooring name, href)`` pair pointing at that section of the
        deployment page beside this one; empty when the deployment page has no
        description section.
    """
    name = ctx.get("mooring_name")
    if not name or not ctx.get("yaml_text"):
        return []
    return [(str(name), f"{name}_report.html#{DESCRIPTION_ANCHOR}")]


#: A record ending more than this many hours before recovery counts as stopped early
#: (shaded in the instrument summary, whose caption states the rule; counted on the
#: array page).
STOPPED_EARLY_HOURS = 12

#: Mean month length in days, for the month form of a duration.
_DAYS_PER_MONTH = 30.44


def _format_seconds(seconds: float | None) -> str:
    """Return a duration as text: whole units under a day, else :func:`format_durations`.

    Parameters
    ----------
    seconds : float or None
        Duration in seconds.

    Returns
    -------
    str
        ``"1 h"``, ``"15 min"``, ``"2 h 30 min"``, ``"30 s"``, ``"13.6 days"``;
        ``"—"`` when missing, not finite or negative.
    """
    if seconds is None or not np.isfinite(seconds) or seconds < 0:
        return "—"
    s = int(round(seconds))
    if s >= 86400:
        return format_durations([seconds])[0]
    if s >= 3600:
        h, m = divmod(s // 60, 60)
        return f"{h} h" + (f" {m} min" if m else "")
    if s >= 60:
        m, r = divmod(s, 60)
        return f"{m} min" + (f" {r} s" if r else "")
    return f"{s} s"


#: Units of a duration table, longest first: (name, seconds); the first a value in
#: the table exceeds is the table's unit (the duration rule: one unit per table).
_DURATION_UNITS: tuple[tuple[str, float], ...] = (
    ("years", 365.25 * 86400),
    ("months", _DAYS_PER_MONTH * 86400),
    ("days", 86400.0),
)


def format_durations(seconds: Sequence[float | None]) -> list[str]:
    """Return durations in one unit: years if any exceeds a year, else months, else days.

    Parameters
    ----------
    seconds : sequence of float or None
        The durations of one table or figure, in seconds.

    Returns
    -------
    list of str
        ``"1.9 years"``, ``"10.1 months"`` or ``"13.6 days"``, one decimal; ``"—"``
        for a missing, non-finite or negative value.
    """
    unit, cells = duration_cells(seconds)
    return [c if c == "—" else f"{c} {unit}" for c in cells]


def duration_cells(seconds: Sequence[float | None]) -> tuple[str, list[str]]:
    """Return a duration column's unit (for its header) and its bare numbers.

    Parameters
    ----------
    seconds : sequence of float or None
        The durations of one table, in seconds.

    Returns
    -------
    unit : str
        ``"years"``, ``"months"`` or ``"days"`` (:func:`format_durations`).
    cells : list of str
        ``"1.9"``, one decimal; ``"—"`` for a missing, non-finite or negative value.
    """
    ok = [s is not None and np.isfinite(s) and s >= 0 for s in seconds]
    longest = max((s for s, good in zip(seconds, ok, strict=True) if good), default=0)
    unit, size = next(
        ((u, n) for u, n in _DURATION_UNITS if longest > n), _DURATION_UNITS[-1]
    )
    return unit, [
        f"{s / size:.1f}" if good else "—" for s, good in zip(seconds, ok, strict=True)
    ]


def span_seconds(start: datetime | None, end: datetime | None) -> float | None:
    """Return the seconds from *start* to *end*, None when either is missing."""
    return None if start is None or end is None else (end - start).total_seconds()


def _format_duration(start: datetime | None, end: datetime | None) -> str:
    """Return one span as text, by the duration rule (:func:`format_durations`)."""
    return format_durations([span_seconds(start, end)])[0]


def _format_clock(s: str | None) -> str | None:
    """Reformat an ISO-8601 timestamp to 'YYYY-MM-DD HH:MM' (minute precision)."""
    if not s:
        return None
    txt = str(s).replace("T", " ").strip()
    # Normalize compact YYYYMMDD to YYYY-MM-DD: Python 3.10's fromisoformat rejects
    # the compact form, and the [:16] fallback then rendered malformed timestamps.
    txt = re.sub(r"^(\d{4})(\d{2})(\d{2})(?=[ ]|$)", r"\1-\2-\3", txt)
    try:
        return datetime.fromisoformat(txt).strftime("%Y-%m-%d %H:%M")
    except ValueError:
        return str(s)[:16]


def _resolve_clock(entry: dict[str, Any]) -> dict[str, Any]:
    """Return one YAML instrument entry's clock correction, as stage 2 applies it.

    Delegates to the single :func:`~oceanarray.mooring.instruments.resolve_clock_correction` so
    the page table cannot disagree with the applied correction or the outlier check.
    """
    from oceanarray.mooring.instruments import (
        is_missing_clock_reading,
        resolve_clock_correction,
    )

    offset_s = float(entry.get("clock_offset", 0) or 0)
    correction = resolve_clock_correction(entry)
    comp_str = entry.get("computer_clock_at_recovery")
    inst_str = entry.get("instrument_clock_at_recovery")
    # "Not read" is about the readings, not the correction: a pair that is present but
    # unknown/empty is not read even when clock_drift_seconds supplies the drift.
    pair_present = comp_str is not None or inst_str is not None
    not_read = pair_present and (
        is_missing_clock_reading(comp_str) or is_missing_clock_reading(inst_str)
    )
    drift_s = (
        correction.seconds
        if correction.source in ("recovery readings", "clock_drift_seconds")
        else None
    )
    method = (
        correction.source
        if correction.source in ("recovery readings", "clock_drift_seconds")
        else "none"
    )

    return {
        "offset_s": offset_s,
        "drift_s": drift_s,
        "method": method,
        "not_read": not_read,
        "computer_time": None
        if not_read or not comp_str
        else _format_clock(str(comp_str)),
        "instrument_time": None
        if not_read or not inst_str
        else _format_clock(str(inst_str)),
        "has_correction": offset_s != 0 or (drift_s is not None and drift_s != 0),
    }


def _check_readable(path: Path, file_type: str) -> tuple[bool, str]:  # noqa: C901
    """Quick format sanity check — reads a few bytes/lines, not the full file."""
    if not path.exists():
        return False, "file missing"
    try:
        size = path.stat().st_size
        if size == 0:
            return False, "empty file"

        if file_type in ("sbe-cnv", "sbe-ascii"):
            with path.open(errors="ignore") as f:
                head = f.read(800)
            if any(
                line.lstrip().startswith(("*", "#")) for line in head.splitlines()[:5]
            ):
                return True, "ok"
            return False, "no SeaBird header markers"

        if file_type in ("nortek-ascii", "nortek-raw"):
            hdr = path.with_suffix(".hdr")
            if not hdr.exists():
                candidates = list(path.parent.glob(path.stem + "*.hdr"))
                if not candidates:
                    return True, "ok (no .hdr found; may fail)"
            return True, "ok"

        if file_type == "nortek-csv-oa":
            with path.open(errors="ignore") as f:
                first = f.readline()
            if ";" in first:
                return True, "ok"
            return False, "expected semicolon delimiter"

        if file_type in ("rbr-rsk", "rbr-dat"):
            with path.open("rb") as f:
                magic = f.read(16)
            if magic[:6] == b"SQLite":
                return True, "ok"
            return False, "not SQLite format"

        return True, "ok (format not deeply checked)"

    except Exception as exc:
        return False, str(exc)[:80]


def _read_pdf_b64(path: Path | None) -> str | None:
    """Return base64-encoded PDF bytes if *path* exists, else None."""
    if path is not None and path.is_file():
        return base64.b64encode(path.read_bytes()).decode("ascii")
    return None


def _resolve_diagram_pdf(proc_dir: Path, mooring_name: str) -> Path | None:
    """Locate the mooring-diagram PDF for a mooring in *proc_dir*, or None."""
    # First match wins: canonical {mooring}_diagram.pdf, then *_single.pdf
    # (mooring_diagram package output, whose stem may be a short prefix such as
    # dsG1_single.pdf), then *_hardware.pdf.
    preferred = proc_dir / f"{mooring_name}_diagram.pdf"
    if preferred.is_file():
        return preferred
    for pattern in ("*_single.pdf", "*_hardware.pdf"):
        # Skip macOS AppleDouble sidecars (._*).
        candidates = sorted(
            p for p in proc_dir.glob(pattern) if not p.name.startswith("._")
        )
        if candidates:
            return candidates[0]
    return None


def _pages_dir(
    mooring_name: str,
    out_dir: PathLike | None,
    report_dir: PathLike | None,
    mooring_dir: Path,
) -> Path:
    """Return a mooring's report folder: *out_dir*, else ``report_dir/<mooring_name>``, else ``<mooring_dir>/report``."""
    if out_dir:
        return Path(out_dir)
    return Path(report_dir) / mooring_name if report_dir else mooring_dir / "report"


# ---------------------------------------------------------------------------
# NC metadata readers
# ---------------------------------------------------------------------------


def _parse_history(history_str: str) -> list[dict[str, str]]:
    """Split a semicolon-delimited NC history attribute into timestamped entries."""
    if not history_str:
        return []
    entries = []
    for part in history_str.split("; "):
        part = part.strip()
        if not part:
            continue
        if ": " in part:
            ts, _, text = part.partition(": ")
            entries.append({"timestamp": ts.strip(), "text": text.strip()})
        else:
            entries.append({"timestamp": "", "text": part})
    return entries


#: A dated history entry's timestamp starts with an ISO date (``2026-07-29T12:10Z``);
#: a header item instead carries a key (``Reader``, ``Stages``) or the processed-by line.
_HISTORY_TS_RE = re.compile(r"^\d{4}-\d\d-\d\d")
_HISTORY_HEADER_KEYS = ("Reader", "Format", "Source file", "Stages")


def _build_history_tables(
    entries: list[dict[str, str]],
) -> tuple[list[tuple[str, str, str]], list[tuple[int, str, str]]]:
    """Split parsed history entries into header ``(label, value, kind)`` and event rows."""
    header_rows: list[tuple[str, str, str]] = []
    events: list[tuple[str, str]] = []
    current_time = ""
    for e in entries:
        ts = e.get("timestamp", "")
        text = e.get("text", "")
        if _HISTORY_TS_RE.match(ts):  # a dated entry
            current_time = ts
            # A |-joined dated entry becomes several rows sharing one time.
            for ev in text.split(" | "):
                events.append((current_time, ev.strip()))
        elif ts in _HISTORY_HEADER_KEYS:
            header_rows.append((ts, text, "code" if ts == "Source file" else "text"))
        elif not ts and "Processed by" in text:
            header_rows.append(("Processed", text, "text"))
        elif not ts:  # an orphan continuation (a qc summary) -> carry the current time
            events.append((current_time, text.strip()))
        else:  # any other "key: value" header item
            header_rows.append((ts, text, "text"))
    # n is the 1-based position in `history`, so the original order survives a sort
    # by any column (events sharing one timestamp would otherwise be unorderable).
    event_rows = [(n, t, ev) for n, (t, ev) in enumerate(events, start=1)]
    return header_rows, event_rows


# Fixed 5 primary variables always shown in the instrument summary table
def _stage_files(
    proc_dir: Path, instrument_type: str, mooring: str, serial: str
) -> dict[str, bool]:
    return {
        f"stage{n}": paths.stage_file(
            proc_dir,
            mooring_name=mooring,
            instrument=instrument_type,
            serial=serial,
            stage=n,
        ).exists()
        for n in (1, 2, 3)
    }


def _format_size(n_bytes: int) -> str:
    """Return a human-readable file size string."""
    for unit in ("B", "KB", "MB", "GB"):
        if n_bytes < 1024:
            return f"{n_bytes:.0f} {unit}"
        n_bytes /= 1024  # type: ignore[assignment]
    return f"{n_bytes:.1f} GB"


def _file_info(path: Path) -> dict[str, str]:
    """Return size and mtime for a file path, or empty strings if it doesn't exist."""
    if not path.exists():
        return {"exists": False, "name": path.name, "size": "", "mtime": ""}
    import datetime as _dt

    st = path.stat()
    mtime = _dt.datetime.fromtimestamp(st.st_mtime, tz=_dt.UTC)
    return {
        "exists": True,
        "name": path.name,
        "size": _format_size(st.st_size),
        "mtime": mtime.strftime("%Y-%m-%d %H:%M UTC"),
    }


#: What each processing step's file holds, in reader words.
_STAGE_WORDS: dict[str, str] = {
    "stage1": "As read",
    "stage2": "Standardized and trimmed",
    "stage3": "Checked",
}


def _stage_file_details(
    proc_dir: Path, instrument_type: str, mooring: str, serial: str
) -> list:
    """Return per-stage file info dicts for template rendering."""
    base = proc_dir / instrument_type / f"{mooring}_{serial}"
    rows = []
    for stage in ("stage1", "stage2", "stage3"):
        p = Path(str(base) + f"_{stage}.nc")
        info = _file_info(p)
        info["label"] = stage.capitalize()
        info["reader_label"] = _STAGE_WORDS[stage]
        rows.append(info)
    return rows


def _instrument_report_href(
    mooring_name: str,
    serial: str,
    in_instrument_subdir: bool = False,
) -> str:
    """Return the relative href for a per-instrument HTML report."""
    import html as _html

    # Instrument reports live in report/instrument/: pages in report/ need the
    # instrument/ prefix, sibling instrument pages need none.
    prefix = "" if in_instrument_subdir else "instrument/"
    return (
        f"{prefix}{_html.escape(mooring_name)}_{_html.escape(str(serial))}_report.html"
    )


def doi_link(doi: object) -> str:
    """Return a DOI as a link to ``https://doi.org/<doi>``, escaped for HTML.

    Parameters
    ----------
    doi : object
        A DOI: bare (``10.xxxx/...``), ``doi:``-prefixed or a ``doi.org`` link.

    Returns
    -------
    str
        ``<a href="https://doi.org/10.xxxx/...">10.xxxx/...</a>``; the value
        escaped as plain text when it is not a DOI; empty for an empty value.
    """
    import html as _html

    from oceanarray.mooring.blocks import bare_doi

    text = "" if doi is None else str(doi).strip()
    bare = bare_doi(text)
    if bare is None:
        return _html.escape(text)
    return (
        f'<a href="https://doi.org/{_html.escape(bare, quote=True)}">'
        f"{_html.escape(bare)}</a>"
    )


def _instrument_report_exists(out_dir: Path, mooring_name: str, serial: str) -> bool:
    """Return True if the per-instrument report file already exists on disk."""
    return (out_dir / "instrument" / f"{mooring_name}_{serial}_report.html").exists()


def _resolve_array_report_href(
    out_dir: Path, in_instrument_subdir: bool = False
) -> str | None:
    """Return a relative href to the top-level array report, or None if absent."""
    # out_dir is expected to be {proc_dir}/{mooring}/report/; a per-instrument
    # report sits one level deeper.
    if out_dir is None:
        return None
    # Navigate up to the top-level proc dir (above the mooring dir)
    candidate = out_dir
    # go up past report/ (if present) and mooring dir
    for _ in range(3 if in_instrument_subdir else 2):
        candidate = candidate.parent
    matches = sorted(
        p for p in candidate.glob("*_array_report.html") if not p.name.startswith(".")
    )
    if not matches:
        return None
    depth = 3 if in_instrument_subdir else 2
    prefix = "../" * depth
    return f"{prefix}{matches[0].name}"
