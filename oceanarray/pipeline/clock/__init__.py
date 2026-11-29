"""Deprecated: the clock modules moved to :mod:`oceanarray.analysis.clock`.

Importing this warns once and maps ``offsets`` and ``deployment`` to the moved modules.
"""

import sys
import warnings

from oceanarray import _deprecated
from oceanarray.analysis.clock import deployment, offsets

warnings.warn(
    "oceanarray.pipeline.clock is deprecated and is removed in "
    f"{_deprecated.REMOVED_IN_NEXT}; use oceanarray.analysis.clock.",
    DeprecationWarning,
    stacklevel=2,
)

sys.modules[f"{__name__}.deployment"] = deployment
sys.modules[f"{__name__}.offsets"] = offsets

__all__ = ["deployment", "offsets"]
