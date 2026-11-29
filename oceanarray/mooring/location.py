"""Geographic position of a mooring: parse and format latitude and longitude."""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

from oceanarray import _deprecated


def _parse_dms(s: str) -> float:
    """Parse 'DD MM.mmm N/S/E/W', signed 'DD MM.mmm' or a float to decimal degrees."""
    # The sign applies to the whole magnitude: "-27 48.000" is -(27 + 48/60) = -27.8,
    # not -27 + 48/60. A leading minus and a trailing S/W are equivalent markers.
    s = s.strip()
    try:
        return float(s)
    except ValueError:
        pass
    parts = s.upper().split()
    hemi = parts[-1] if parts[-1] in ("N", "S", "E", "W") else None
    nums = parts[:-1] if hemi else parts
    negative = nums[0].startswith("-") or hemi in ("S", "W")
    magnitude = sum(abs(float(x)) / 60.0**i for i, x in enumerate(nums))
    return -magnitude if negative else magnitude


def parse_coordinate(value: Any) -> float | None:
    """Parse one latitude or longitude to signed decimal degrees.

    Accepts a number, decimal degrees (``"-40.2772"``) or degrees and decimal minutes
    with an optional hemisphere (``"65 43.913 N"``); a minus and ``S``/``W`` are equivalent.

    Parameters
    ----------
    value : Any
        The value as given in a mooring YAML.

    Returns
    -------
    float or None
        None when absent, unparseable or not finite.
    """
    if value is None or value == "":
        return None
    try:
        parsed = _parse_dms(str(value))
    except (ValueError, IndexError):
        return None
    return parsed if math.isfinite(parsed) else None


def format_latlon(
    latitude: float | None = None,
    longitude: float | None = None,
    *,
    ndp: int = 4,
    lat: float | None = None,
    lon: float | None = None,
) -> tuple[str, str]:
    """Return (lat, lon) as hemisphere-suffixed strings, e.g. ``("65.7319° N", "27.8000° W")``.

    The magnitude is unsigned, so a value never has both a minus and a hemisphere letter.

    Parameters
    ----------
    latitude, longitude : float
        Signed decimal degrees; 0 takes the positive hemisphere.
    ndp : int, optional
        Decimal places (default 4 ≈ 11 m).
    lat : float, optional
        Deprecated name of *latitude*; removed in 0.8.0.
    lon : float, optional
        Deprecated name of *longitude*; removed in 0.8.0.

    Returns
    -------
    tuple[str, str]
        ``(lat_str, lon_str)``.
    """
    latitude = _deprecated.resolve_keyword(
        "oceanarray.location.format_latlon(lat=)",
        latitude,
        lat,
        required="latitude",
    )
    longitude = _deprecated.resolve_keyword(
        "oceanarray.location.format_latlon(lon=)",
        longitude,
        lon,
        required="longitude",
    )
    lat_hemi = "N" if latitude >= 0 else "S"
    lon_hemi = "E" if longitude >= 0 else "W"
    return (
        f"{abs(latitude):.{ndp}f}° {lat_hemi}",
        f"{abs(longitude):.{ndp}f}° {lon_hemi}",
    )


def format_ddm(value: float, *, is_lat: bool) -> str:
    """Return a position as degrees and decimal minutes, e.g. ``"65° 43.91′ N"``.

    Rounded before the split, so minutes never read ``60.00′``; zero takes ``N``/``E``.

    Parameters
    ----------
    value : float
        Latitude or longitude in signed decimal degrees.
    is_lat : bool
        True for a latitude (``N``/``S``), False for a longitude (``E``/``W``).

    Returns
    -------
    str
        Two-digit degrees for a latitude, three for a longitude (``"027° 48.00′ W"``).
    """
    hundredths = round(abs(value) * 6000)  # whole hundredths of a minute
    deg, hundredths = divmod(hundredths, 6000)
    pos, neg = ("N", "S") if is_lat else ("E", "W")
    hemi = neg if value < 0 and (deg or hundredths) else pos
    return f"{deg:0{2 if is_lat else 3}d}° {hundredths / 100:05.2f}′ {hemi}"


LATLON_UNKNOWN_SOURCE = "unknown (defaulting to 0, 0)"

#: Position key pairs of a mooring YAML, in the order they are tried.
LATLON_KEY_PAIRS: tuple[tuple[str, str], ...] = (
    ("seabed_latitude", "seabed_longitude"),
    ("deployment_latitude", "deployment_longitude"),
    ("planned_latitude", "planned_longitude"),
    ("latitude", "longitude"),
)


def parse_latlon(
    mooring_dict: Mapping | None = None, *, cfg: Mapping | None = None
) -> tuple[float, float]:
    """Return (lat, lon) in decimal degrees from a loaded mooring YAML.

    Parameters
    ----------
    mooring_dict : Mapping
        The loaded mooring YAML.
    cfg : Mapping, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    tuple[float, float]
        ``(latitude, longitude)``; ``(0.0, 0.0)`` when none is found.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mooring.location.parse_latlon(cfg=)",
        mooring_dict,
        cfg,
        required="mooring_dict",
    )
    lat, lon, _ = parse_latlon_with_source(mooring_dict)
    return lat, lon


def is_unknown_latlon_source(source: str) -> bool:
    """Return whether *source* is the no-position sentinel.

    Parameters
    ----------
    source : str
        The source key from :func:`parse_latlon_with_source`.

    Returns
    -------
    bool
        True for :data:`LATLON_UNKNOWN_SOURCE`.
    """
    return source == LATLON_UNKNOWN_SOURCE


def parse_latlon_with_source(
    mooring_dict: Mapping | None = None, *, cfg: Mapping | None = None
) -> tuple[float, float, str]:
    """Return (lat, lon, source_key) from a loaded mooring YAML.

    Both come from one key pair of :data:`LATLON_KEY_PAIRS`, in order; a pair at
    (0, 0), unparseable or not finite is skipped and a later pair used instead.

    Parameters
    ----------
    mooring_dict : Mapping
        The loaded mooring YAML, or a product's attributes.
    cfg : Mapping, optional
        Deprecated name of *mooring_dict*; removed in 0.8.0.

    Returns
    -------
    tuple[float, float, str]
        ``(latitude, longitude, source_key)``, e.g. ``'seabed_latitude/seabed_longitude'``;
        ``(0.0, 0.0, LATLON_UNKNOWN_SOURCE)`` when none is found.
    """
    mooring_dict = _deprecated.resolve_keyword(
        "oceanarray.mooring.location.parse_latlon_with_source(cfg=)",
        mooring_dict,
        cfg,
        required="mooring_dict",
    )
    for lat_key, lon_key in LATLON_KEY_PAIRS:
        lat_v = parse_coordinate(mooring_dict.get(lat_key))
        lon_v = parse_coordinate(mooring_dict.get(lon_key))
        if lat_v is None or lon_v is None:
            continue  # absent, unparseable or non-finite: try the next pair
        if lat_v == 0.0 and lon_v == 0.0:
            continue  # treat (0, 0) as an unfilled placeholder
        return lat_v, lon_v, f"{lat_key}/{lon_key}"
    return 0.0, 0.0, LATLON_UNKNOWN_SOURCE
