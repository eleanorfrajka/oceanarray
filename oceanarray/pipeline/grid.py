"""Grid a mooring's stack onto regular pressure levels: the pure :func:`grid`."""

import logging
import warnings
from collections.abc import Iterable, Mapping
from pathlib import Path

import numpy as np
import xarray as xr

from oceanarray import _deprecated, paths, provenance
from oceanarray.config import parameters as params
from oceanarray.exceptions import MooringError
from oceanarray.history import append_history
from oceanarray.mask_flags import (
    STACK_ATTR,
    from_attrs,
    mask_flags_text,
    resolve_grid_mask_flags,
    resolve_mask_flags,
    to_json,
)
from oceanarray.originator_flags import MAPPED_SUFFIX
from oceanarray.paths import PathLike
from oceanarray.physics import speed_direction
from oceanarray.pipeline import _attribution as attribution
from oceanarray.pipeline import masking
from oceanarray.pipeline.concat import _chunks, _is_site_stack, own_levels
from oceanarray.pipeline.dataset import canonical_grid_attrs
from oceanarray.pipeline.units import to_canonical_units
from oceanarray.writers import dtypes, write
from oceanarray.writers.netcdf import as_stored

log = logging.getLogger(__name__)

#: Derived from the gridded east and north velocity rather than interpolated: a
#: direction interpolated across 0/360° would point the wrong way.
_FROM_COMPONENTS: frozenset[str] = frozenset({"current_speed", "current_direction"})

#: Variables on the levels that are not gridded. Instrument-frame and beam
#: velocities are excluded because the rotation to east/north/up is already
#: applied; diagnostics (amplitude, correlation, battery, orientation) have no
#: meaning between instruments; ``velocity_flag`` is a flag, not physics.
_GRID_EXCLUDE: frozenset[str] = frozenset(
    {
        "velocity_x",
        "velocity_y",
        "velocity_z",
        "velocity_beam1",
        "velocity_beam2",
        "velocity_beam3",
        "amplitude",
        "correlation",
        "battery_voltage",
        "velocity_flag",
        "tilt_from_pressure",
        "tilt_pressure_ref_hab",
        "heading",
        "pitch",
        "roll",
    }
)


def grid(  # noqa: C901
    ds_stack: xr.Dataset,
    *,
    pmin: float | None = None,
    pmax: float | None = None,
    dp: float | None = None,
    mask_flags: Iterable[int] | Mapping[str, Iterable[int]] | None = None,
) -> xr.Dataset:
    """Interpolate a mooring stack, or a site stack, onto a regular pressure grid.

    Pure function, no file I/O: linear in pressure at each time step, no extrapolation.
    Hidden values are left out first: a value whose ``<var>_qc`` or
    ``<var>_qc_originator_mapped`` is in the rule (``stack_mask_flags``, default 4); the
    velocity group also by ``velocity_flag`` and the ADCP seabed, percent-good and
    error-velocity flags.

    A site stack is gridded one mooring per profile (the deployment ``deployment_index``
    names); the overlap block is not gridded, turnarounds stay empty, and the grid carries
    ``deployment_index`` and the ``DEPLOYMENT`` record.

    Parameters
    ----------
    ds_stack : xarray.Dataset
        A mooring stack (:func:`oceanarray.pipeline.stack.stack`) or a site stack.
    pmin, pmax, dp : float or None, optional
        The pressure grid [dbar]; default ``GRID_PMIN_DBAR``, ``GRID_PMAX_DBAR``, ``GRID_DP_DBAR``.
    mask_flags : iterable of int, or Mapping of str to iterable of int, optional
        The grid's rule (``grid_mask_flags``), at least the stack's; default the stack's.

    Returns
    -------
    xarray.Dataset
        The gridded product on ``(time, pressure)``.

    Raises
    ------
    oceanarray.exceptions.MooringError
        The stack has no ``pressure``.
    ValueError
        *mask_flags* is invalid or drops a flag the stack hides.
    """
    if STACK_ATTR not in ds_stack.attrs:
        # A stack written before the rule was recorded (its values are already
        # masked with 3, 4 and 9): say which rule the grid uses.
        log.warning(
            f"  {ds_stack.attrs.get('mooring_name', 'stack')}: the stack records no "
            f"{STACK_ATTR}; the grid uses the default "
            f"{list(params.MASK_FLAGS)}"
        )
    flags = resolve_grid_mask_flags(
        from_attrs(ds_stack.attrs),
        None if mask_flags is None else resolve_mask_flags(mask_flags),
    )
    pmin = params.GRID_PMIN_DBAR if pmin is None else pmin
    pmax = params.GRID_PMAX_DBAR if pmax is None else pmax
    dp = params.GRID_DP_DBAR if dp is None else dp
    p_grid = np.arange(pmin, pmax + dp * 0.5, dp)
    n_p = len(p_grid)

    # Canonicalise the stack's units (idempotent on a 0.5.0 stack; rewrites a
    # pre-0.5.0 one) so the grid inherits one spelling per quantity.
    ds = to_canonical_units(ds_stack, stage="grid")
    site = _is_site_stack(ds)
    level_dim = "N_DEPTHS" if site else "N_LEVELS"
    n_time = ds.sizes["time"]
    n_instr = ds.sizes[level_dim]

    log.info(
        f"Gridding {n_instr} {'depths' if site else 'instruments'} → {n_p} pressure "
        f"levels ({pmin:.0f}:{dp:.0f}:{pmax:.0f} dbar) × {n_time} time steps"
    )

    _warn_slow_instruments(ds)

    if "pressure" not in ds.data_vars:
        raise MooringError(
            f"{ds_stack.attrs.get('mooring_name', 'stack')}: no 'pressure' variable "
            "in the stack; cannot grid vertically"
        )

    own = own_levels(ds) if site else None

    def _values(name: str) -> np.ndarray:
        values = ds[name].values.astype(np.float64)
        if own is not None:
            values[~own] = np.nan
        return values

    pressure = _values("pressure")  # (time, levels)
    pressure[masking.flagged(ds, "pressure", flags)] = np.nan

    # Physics variables on the (time, levels) grid, excluding pressure and QC
    # flags; the excluded ones present are named, not dropped silently.
    candidates = [
        v
        for v in ds.data_vars
        if v not in ("pressure", "level_index")
        and ds[v].dims == ("time", level_dim)
        and not v.endswith(("_qc", MAPPED_SUFFIX))
    ]
    grid_vars = [
        v for v in candidates if v not in _GRID_EXCLUDE and v not in _FROM_COMPONENTS
    ]
    excluded = sorted(v for v in candidates if v in _GRID_EXCLUDE)
    if excluded:
        log.debug(
            f"  NOTE: {len(excluded)} variable(s) not gridded (instrument-frame, "
            f"diagnostic or flag): {', '.join(excluded)}"
        )

    stacked: dict[str, np.ndarray] = {
        v: np.full((n_p, n_time), np.nan) for v in grid_vars
    }
    var_data = {v: _values(v) for v in grid_vars}

    # Left out before vertical interpolation: either flag set in the rule.
    for v in grid_vars:
        var_data[v][masking.flagged(ds, v, flags)] = np.nan

    for t in range(n_time):
        p_col = pressure[t, :]
        p_valid_mask = np.isfinite(p_col)
        if p_valid_mask.sum() < 2:
            continue

        for vname in grid_vars:
            v_col = var_data[vname][t, :]
            both_valid = p_valid_mask & np.isfinite(v_col)
            if both_valid.sum() < 2:
                continue
            p_v = p_col[both_valid]
            v_v = v_col[both_valid]
            sort_idx = np.argsort(p_v)
            stacked[vname][:, t] = np.interp(
                p_grid,
                p_v[sort_idx],
                v_v[sort_idx],
                left=np.nan,
                right=np.nan,
            )

    # Build output dataset; skip variables that are entirely NaN
    data_vars: dict = {}
    for vname in grid_vars:
        if not np.all(np.isnan(stacked[vname])):
            a = dict(ds[vname].attrs)
            a["vertical_interpolation"] = (
                f"linear in pressure; no extrapolation outside {pmin:.0f}–{pmax:.0f} dbar"
            )
            data_vars[vname] = xr.Variable(
                ("time", "pressure"), stacked[vname].T, attrs=a
            )
    if "east_velocity" in data_vars and "north_velocity" in data_vars:
        data_vars.update(_speed_direction(ds, stacked, pmin, pmax))
    if site:
        data_vars["deployment_index"] = ds["deployment_index"].variable
        data_vars.update(
            {v: ds[v].variable for v in ds.data_vars if ds[v].dims == ("DEPLOYMENT",)}
        )

    ds_out = xr.Dataset(
        data_vars,
        coords={
            "time": ds["time"],
            "pressure": xr.Variable(
                "pressure",
                p_grid,
                {
                    "units": "dbar",
                    "long_name": "sea water pressure",
                    "standard_name": "sea_water_pressure",
                    "axis": "Z",
                    "positive": "down",
                },
            ),
        },
    )

    ds_out.attrs.update(
        {
            **ds.attrs,
            "data_mode": "P",
            "pmin_dbar": pmin,
            "pmax_dbar": pmax,
            "dp_dbar": dp,
            "grid_mask_flags": to_json(flags),
        }
    )
    append_history(
        ds_out,
        f"flags: values flagged {mask_flags_text(flags)} left out before gridding "
        "(grid_mask_flags)",
    )
    append_history(
        ds_out,
        f"grid: linear interpolation in pressure onto {dp:g} dbar levels "
        f"({pmin:g}–{pmax:g} dbar), no extrapolation"
        + (
            ", one mooring per profile (the one `deployment_index` names), the "
            "overlap block not gridded, turnarounds empty"
            if site
            else ""
        ),
    )
    # The grid's own citation, built from the sources it was derived from (each
    # deployment's, on a site grid).
    record = {
        v: ds[v].values for v in ds.data_vars if v.startswith("deployment_source_")
    }
    attribution.apply_product_citation(
        ds_out,
        f"{ds.attrs.get('mooring_name', '')} {'site grid' if site else 'grid'}".strip(),
        attribution.deployment_sources(ds.attrs, record),
    )

    return as_stored(to_canonical_units(ds_out, stage="grid"))


def _speed_direction(
    ds: xr.Dataset, stacked: Mapping[str, np.ndarray], pmin: float, pmax: float
) -> dict[str, xr.Variable]:
    """Return current speed and direction from the gridded east and north velocity."""
    east, north = stacked["east_velocity"].T, stacked["north_velocity"].T
    note = (
        "from the gridded east_velocity and north_velocity (each linear in pressure; "
        f"no extrapolation outside {pmin:.0f}–{pmax:.0f} dbar)"
    )
    speed, direction = speed_direction(east, north)
    values = {"current_speed": speed, "current_direction": direction}
    return {
        name: xr.Variable(
            ("time", "pressure"),
            values[name],
            attrs={
                **(dict(ds[name].attrs) if name in ds else params.cf_attrs(name)),
                "vertical_interpolation": note,
            },
        )
        for name in values
    }


def grid_stale_reason(
    grid_path: Path,
    stack_path: Path,
    *,
    pmin: float,
    pmax: float,
    dp: float,
    mask_flags: Mapping[str, Iterable[int]] | None = None,
) -> str | None:
    """Return why the grid at *grid_path* must be rebuilt, or None when it is current.

    Current means built from the stack on disk (same SHA-256), same levels and ``mask_flags``, same release.

    Parameters
    ----------
    grid_path : pathlib.Path
        The existing ``<name>_grid.nc``.
    stack_path : pathlib.Path
        The stack it would be built from.
    pmin, pmax, dp : float
        The new pressure levels [dbar].
    mask_flags : Mapping, optional
        The grid's rule, or None for the stack's.

    Returns
    -------
    str or None
        The first reason found, or None.
    """
    if not grid_path.exists():
        return "no grid yet"
    with xr.open_dataset(grid_path, engine="netcdf4") as old:
        attrs = canonical_grid_attrs(old.attrs)
    if (reason := provenance.release_change_reason(attrs)) is not None:
        return reason
    if attrs.get("stack_sha256") != provenance.sha256(stack_path):
        return f"{stack_path.name} changed"
    key = dtypes.changed_attr(
        attrs,
        {"pmin_dbar": float(pmin), "pmax_dbar": float(pmax), "dp_dbar": float(dp)},
    )
    if key is not None:
        return f"{key} changed"
    with xr.open_dataset(stack_path, engine="netcdf4") as stack:
        stack_flags = from_attrs(stack.attrs)
    try:
        flags = resolve_grid_mask_flags(
            stack_flags,
            None if mask_flags is None else resolve_mask_flags(mask_flags),
        )
    except ValueError:
        return "mask_flags changed"  # the rebuild reports why it cannot grid
    if attrs.get("grid_mask_flags") != to_json(flags):
        return "mask_flags changed"
    return None


def _grid_file(
    ds_stack: xr.Dataset,
    mooring: dict,
    mooring_dir: Path,
    *,
    pmin: float,
    pmax: float,
    dp: float,
    mask_flags: Mapping[str, Iterable[int]] | None = None,
    stack_path: Path | None = None,
    force: bool = True,
) -> Path:
    """Grid *ds_stack* and write ``<name>_grid.nc``, keeping a current one unless *force*; return its path."""
    out_path = paths.product_file(
        mooring_dir, mooring_name=mooring["name"], product="grid"
    )
    reason = "rebuild forced"
    if stack_path is not None and not force:
        reason = grid_stale_reason(
            out_path, stack_path, pmin=pmin, pmax=pmax, dp=dp, mask_flags=mask_flags
        )
        if reason is None:
            log.info("%s: grid current (%s)", mooring["name"], out_path.name)
            return out_path
    try:
        ds = grid(ds_stack, pmin=pmin, pmax=pmax, dp=dp, mask_flags=mask_flags)
    except MooringError:
        raise  # already names the mooring
    except ValueError as exc:
        # A rule that drops a flag the stack hides, or bad levels: the existing
        # grid stays as it is.
        raise MooringError(f"{mooring.get('name', 'mooring')}: {exc}") from exc
    if stack_path is not None:
        ds.attrs["stack_file"] = Path(stack_path).name
        ds.attrs["stack_sha256"] = provenance.sha256(stack_path)
        append_history(ds, f"grid rebuilt: {reason}")
    return write(ds, out_path, overwrite=True)


def site_levels(ds: xr.Dataset, dp: float) -> tuple[float, float]:
    """Return the default pressure range of a site grid: its instruments' span, to whole *dp*.

    The low and high percentiles (``SITE_GRID_PERCENTILES``, 5 and 95) of the shallowest and
    deepest depths' pressure, so an instrument riding off its usual depth stays on the grid.

    Parameters
    ----------
    ds : xarray.Dataset
        A site stack.
    dp : float
        The grid spacing [dbar].

    Returns
    -------
    tuple of float
        ``(pmin, pmax)``, rounded outward, ``pmin`` ≥ 0.

    Raises
    ------
    oceanarray.exceptions.MooringError
        No depth has a finite pressure.
    """
    pressure = ds["pressure"].values.astype(float)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)  # an empty depth's median
        median = np.nanmedian(pressure, axis=0)
    if not np.isfinite(median).any():
        raise MooringError(
            f"{ds.attrs.get('site_name', 'site stack')}: no depth of the site stack "
            "has a finite pressure"
        )
    low, high = params.SITE_GRID_PERCENTILES
    lo = float(np.nanpercentile(pressure[:, np.nanargmin(median)], low))
    hi = float(np.nanpercentile(pressure[:, np.nanargmax(median)], high))
    return max(0.0, np.floor(lo / dp) * dp), float(np.ceil(hi / dp) * dp)


def _warn_other_settings(ds: xr.Dataset, used: Mapping[str, object]) -> None:
    """Warn for each deployment whose own ``grid:`` settings differ from the site grid's."""
    from oceanarray import mooring

    if "deployment_settings" not in ds:
        return
    for name, text in zip(
        ds["deployment_name"].values, ds["deployment_settings"].values, strict=True
    ):
        own = mooring.settings_from_yaml(str(text)).get("grid") or {}
        if not isinstance(own, Mapping):
            continue
        differ = []
        for key, value in own.items():
            if key == "mask_flags":
                try:
                    same = resolve_mask_flags(value) == used[key]
                except ValueError:
                    same = False
            else:
                try:
                    same = key in used and float(value) == float(used[key])
                except (TypeError, ValueError):
                    same = False
            if not same:
                differ.append(f"{key} {value}")
        if differ:
            log.warning(
                f"{name}'s own grid: settings ({', '.join(differ)}) differ "
                "from the site grid's; the site grid uses the call's (recorded in the file)."
            )


def grid_site(
    stackcat: PathLike,
    *,
    pmin: float | None = None,
    pmax: float | None = None,
    dp: float | None = None,
    mask_flags: Iterable[int] | Mapping[str, Iterable[int]] | None = None,
    force: bool = False,
    overwrite: bool | None = None,
) -> Path:
    """Grid a site stack and write ``<site>_gridcat.nc`` beside it.

    Parameters
    ----------
    stackcat : str or Path
        The site stack, ``<site>_stackcat.nc``.
    pmin, pmax : float, optional
        Pressure range [dbar]; default :func:`site_levels` (deployments' ``grid:`` ignored, with a warning).
    dp : float, optional
        Grid spacing [dbar]; default ``GRID_DP_DBAR``.
    mask_flags : iterable of int, or Mapping of str to iterable of int, optional
        As for :func:`grid`.
    force : bool, optional
        Replace an existing site grid.
    overwrite : bool, optional
        Deprecated name of *force*; removed in 0.8.0.

    Returns
    -------
    Path
        The site grid's path.

    Raises
    ------
    oceanarray.exceptions.MooringError
        Not a site stack, the output exists without *force*, or a bad setting.
    """
    force = bool(
        _deprecated.resolve_keyword(
            "oceanarray.pipeline.grid.grid_site(overwrite=)", force or None, overwrite
        )
    )
    stackcat = Path(stackcat)
    with xr.open_dataset(stackcat, engine="netcdf4") as opened:
        ds = opened.load()
    if not _is_site_stack(ds):
        raise MooringError(
            f"{stackcat} is not a site stack (oceanarray concat output)."
        )
    site = str(ds.attrs.get("site_name") or stackcat.name.removesuffix("_stackcat.nc"))
    out_path = paths.product_file(stackcat.parent, mooring_name=site, product="gridcat")
    if out_path.exists() and not force:
        raise MooringError(f"{out_path} exists; pass force=True (CLI --force).")
    step = float(dp) if dp is not None else params.GRID_DP_DBAR
    try:
        if not step > 0:
            raise ValueError(f"dp={step:g} must be > 0")
        lo, hi = site_levels(ds, step)
        top = float(pmin) if pmin is not None else lo
        bottom = float(pmax) if pmax is not None else hi
        if bottom <= top:
            raise ValueError(f"pmax={bottom:g} must be above pmin={top:g}")
        flags = resolve_grid_mask_flags(
            from_attrs(ds.attrs),
            None if mask_flags is None else resolve_mask_flags(mask_flags),
        )
        _warn_other_settings(
            ds, {"pmin": top, "pmax": bottom, "dp": step, "mask_flags": flags}
        )
        out = grid(
            ds,
            pmin=top,
            pmax=bottom,
            dp=step,
            mask_flags=flags,
        )
    except MooringError:
        raise  # already names the site
    except ValueError as exc:
        raise MooringError(f"{site}: cannot grid the site stack: {exc}") from exc
    out.attrs["stackcat_file"] = stackcat.name
    out.attrs["stackcat_sha256"] = provenance.sha256(stackcat)
    write(out, out_path, overwrite=force, chunks=_chunks(out))
    log.info(f"wrote {out_path}")
    return out_path


def _warn_slow_instruments(ds: xr.Dataset) -> None:
    """Warn for the instruments the stack recorded as sampling slower than its step."""
    slow = ds.attrs.get("instruments_slower_than_step")
    if slow:
        log.warning(
            f"sampled slower than the stack step: {slow}; the grid leaves "
            "the steps between their samples empty."
        )
