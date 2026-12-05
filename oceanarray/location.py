"""Deprecated: moved to :mod:`oceanarray.mooring.location`; removed in 0.8.0.

Every name still imports from here, with a DeprecationWarning naming its new home.
"""

from oceanarray import _deprecated
from oceanarray.mooring import location as _new


def _format_latlon(lat: float, lon: float, *, ndp: int = 4) -> tuple[str, str]:
    """Return ``(lat, lon)`` as 0.6.2's ``format_latlon`` did: decimal degrees, *ndp* places."""
    return (
        _new.latitude_text(lat, format="decimal", decimals=ndp),
        _new.longitude_text(lon, format="decimal", decimals=ndp),
    )


def _format_ddm(value: float, *, is_lat: bool) -> str:
    """Return *value* as 0.6.2's ``format_ddm`` did: degrees and decimal minutes."""
    return (_new.latitude_text if is_lat else _new.longitude_text)(value)


__getattr__ = _deprecated.moved_names(
    __name__,
    {"format_latlon": lambda: _format_latlon, "format_ddm": lambda: _format_ddm},
    moved=_new,
)
