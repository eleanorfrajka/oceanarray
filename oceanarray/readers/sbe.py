"""Sea-Bird (SBE) raw-file helpers."""

import calendar
import re
import tempfile
from pathlib import Path

from oceanarray import _deprecated
from oceanarray.paths import PathLike


def repair_sbe_ascii(
    path: PathLike | None = None, *, file_path: PathLike | None = None
) -> Path:
    """Return the path of *path* with SBE ASCII format issues fixed (*path* itself when none).

    Parameters
    ----------
    path : str or os.PathLike
        The Sea-Bird ASCII file.
    file_path : str or os.PathLike, optional
        Deprecated name of *path*; removed in 0.8.0.

    Returns
    -------
    pathlib.Path
        *path*, or a temporary copy with the fixes.
    """
    path = Path(
        _deprecated.resolve_keyword(
            "oceanarray.readers.sbe.repair_sbe_ascii(file_path=)",
            path,
            file_path,
            required="path",
        )
    )
    # Some SBE software writes MM-DD-YYYY dates instead of DD Mon YYYY, and no space after
    # a comma before a negative value (e.g. '1.23,-0.01').
    MONTHS = {f"{i:02d}": calendar.month_abbr[i] for i in range(1, 13)}
    content = path.read_text()

    needs_fix = re.search(r"\b\d{2}-\d{2}-\d{4}\b", content) or re.search(
        r",(?! )", content
    )
    if not needs_fix:
        return path

    def _replace_date(m: re.Match) -> str:
        mm, dd, yyyy = m.group(1), m.group(2), m.group(3)
        return f"{dd} {MONTHS[mm]} {yyyy}"

    normalized = re.sub(r"\b(\d{2})-(\d{2})-(\d{4})\b", _replace_date, content)
    normalized = re.sub(r",(?! )", ", ", normalized)

    with tempfile.NamedTemporaryFile(mode="w", suffix=".asc", delete=False) as tmp:
        tmp.write(normalized)
        tmp_name = tmp.name
    return Path(tmp_name)
