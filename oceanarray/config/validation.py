"""Deprecated: moved to :mod:`oceanarray.mooring.validation`; removed in 0.8.0.

Every name still imports from here, with a DeprecationWarning naming its new home.
"""

from oceanarray import _deprecated
from oceanarray.mooring import validation as _new

#: Released names now private in the moved module.
_PRIVATE = {
    "validate_mooring": lambda: _new._validate_mooring,
    "check_serials": lambda: _new._check_serials,
}

__getattr__ = _deprecated.moved_names(__name__, _PRIVATE, moved=_new)
