"""Time filters applied to a series before it is gridded."""

from __future__ import annotations

import numpy as np


def filter_sigma_tukey(
    data: np.ndarray, window_samples: int, alpha: float = 0.5
) -> np.ndarray:
    """Apply a NaN-aware Tukey moving average along axis 1 (time).

    Each point is the weighted mean of the finite values in the window, so gaps never spread; NaN under 10 % weight.

    Parameters
    ----------
    data : np.ndarray
        ``(n_pressure, n_time)``, NaN for missing.
    window_samples : int
        Window length; < 3 or ≥ n_time returns a copy.
    alpha : float, optional
        Tukey shape in ``[0, 1]``: 0 rectangular, 1 Hann.

    Returns
    -------
    np.ndarray
        Same shape; all-NaN rows unchanged.
    """
    from scipy.signal import convolve
    from scipy.signal.windows import tukey

    if window_samples < 3 or window_samples >= data.shape[1]:
        return data.copy()
    w = tukey(window_samples, alpha=alpha).astype(np.float64)
    w /= w.sum()
    n_p = data.shape[0]
    result = data.copy()
    for k in range(n_p):
        col = data[k, :]
        finite = np.isfinite(col)
        if not finite.any():
            continue
        smoothed = convolve(np.where(finite, col, 0.0), w, mode="same")
        wsum = convolve(finite.astype(float), w, mode="same")
        with np.errstate(invalid="ignore"):
            result[k, :] = np.where(wsum > 0.1, smoothed / wsum, np.nan)
    return result
