"""Tick choices for axes and colorbars that the default locators do not make."""

from __future__ import annotations

import matplotlib.ticker as mticker
import numpy as np

#: Round steps, as multiples of a power of ten, for ticks and color levels.
NICE_STEPS = (1, 2, 2.5, 5, 10)


def nice_locator(max_ticks: int = 6) -> mticker.MaxNLocator:
    """Return a locator for at most *max_ticks* ticks on a :data:`NICE_STEPS` step.

    Parameters
    ----------
    max_ticks : int, optional
        Most intervals.

    Returns
    -------
    matplotlib.ticker.MaxNLocator
        The locator; its ticks may pass the range by one step.
    """
    return mticker.MaxNLocator(nbins=max_ticks, steps=list(NICE_STEPS))


def nice_ticks(vmin: float, vmax: float, *, max_ticks: int = 6) -> np.ndarray:
    """Return at most *max_ticks* round ticks within ``[vmin, vmax]``.

    Parameters
    ----------
    vmin, vmax : float
        Range.
    max_ticks : int, optional
        Most ticks.

    Returns
    -------
    numpy.ndarray
        The ticks inside the range, on a :data:`NICE_STEPS` step.
    """
    ticks = nice_locator(max_ticks).tick_values(vmin, vmax)
    return ticks[(ticks >= vmin) & (ticks <= vmax)]


#: Tick steps for compass directions, in degrees, finest first.
DIRECTION_TICK_STEPS = (10, 30, 45, 90, 180)


def direction_ticks(
    vmin: float = 0.0, vmax: float = 360.0, *, max_ticks: int = 6
) -> np.ndarray:
    """Return at most *max_ticks* direction ticks in ``[vmin, vmax]``, on a step of 10, 30, 45, 90 or 180°.

    Parameters
    ----------
    vmin, vmax : float, optional
        Range in degrees; default the whole circle.
    max_ticks : int, optional
        Most ticks.

    Returns
    -------
    numpy.ndarray
        The ticks, on the finest step that keeps them within *max_ticks*.
    """
    for step in DIRECTION_TICK_STEPS:
        ticks = np.arange(np.ceil(vmin / step) * step, vmax + 1e-9, step)
        if ticks.size <= max_ticks:
            return ticks
    return ticks
