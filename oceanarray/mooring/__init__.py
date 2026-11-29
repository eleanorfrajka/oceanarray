"""The mooring YAML (``*.mooring.yaml``) and what it describes.

Submodules: ``load_yaml``, ``check_yaml``, ``write_yaml``, ``yaml_keys``, ``settings``,
``validation``, ``blocks``, ``instruments``, ``location`` and ``catalog``; the names
below are used as ``oceanarray.mooring.<name>``.
"""

from oceanarray.mooring.check_yaml import check, serial_collision_errors
from oceanarray.mooring.load_yaml import folder_mooring_path, load, load_array
from oceanarray.mooring.settings import (
    OPTIONAL_REPORT_SECTIONS,
    SETTINGS_BLOCKS,
    resolve_report_sections,
    resolve_spectrum_markers,
    settings_from_yaml,
    settings_yaml,
)
from oceanarray.mooring.write_yaml import save, template
from oceanarray.mooring.yaml_keys import (
    DEPLOYMENT_CODE_PATTERN,
    KNOWN_KEYS,
    SOURCE_FIELDS,
)

__all__ = [
    "DEPLOYMENT_CODE_PATTERN",
    "KNOWN_KEYS",
    "OPTIONAL_REPORT_SECTIONS",
    "SETTINGS_BLOCKS",
    "SOURCE_FIELDS",
    "check",
    "folder_mooring_path",
    "load",
    "load_array",
    "resolve_report_sections",
    "resolve_spectrum_markers",
    "save",
    "serial_collision_errors",
    "settings_from_yaml",
    "settings_yaml",
    "template",
]
