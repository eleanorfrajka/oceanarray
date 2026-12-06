"""Load one mooring YAML (``*.mooring.yaml``), refusing it on an ERROR; read an array YAML.

The file is shared with moordiag, so :func:`load` keeps every key and value as written.
"""

from collections.abc import Mapping
from pathlib import Path

import yaml

from oceanarray import _deprecated
from oceanarray.exceptions import MooringError
from oceanarray.mooring.check_yaml import (
    _check_data,
    _file_stem,
    _resolve_relative_paths,
)
from oceanarray.paths import PathLike


def _resolve_path(mooring: PathLike, proc_dir: PathLike | None) -> Path:
    """Resolve a reference (a YAML path, or a bare name + *proc_dir*) to a YAML path."""
    path = Path(mooring)
    if path.suffix in {".yaml", ".yml"} or path.exists():
        return path
    if proc_dir is not None:
        name = str(mooring)
        return Path(proc_dir) / name / f"{name}.mooring.yaml"
    return path


def folder_mooring_path(folder: PathLike, caller: str) -> Path:
    """Return the path of the one ``*.mooring.yaml`` in *folder*.

    Parameters
    ----------
    folder : str or os.PathLike
        The mooring's folder.
    caller : str
        The function or command the error names.

    Returns
    -------
    pathlib.Path
        The mooring YAML.

    Raises
    ------
    MooringError
        When *folder* holds none or more than one.
    """
    found = sorted(Path(folder).glob("*.mooring.yaml"))
    if len(found) != 1:
        raise MooringError(
            f"{folder} holds {len(found)} '*.mooring.yaml' files; "
            f"{caller} needs exactly one (or point at the file)."
        )
    return found[0]


def load(
    mooring_path: PathLike | Mapping | None = None,
    *,
    proc_dir: PathLike | None = None,
    mooring: PathLike | Mapping | None = None,
) -> dict:
    """Load and validate one mooring YAML.

    Parameters
    ----------
    mooring_path : str or os.PathLike
        The ``*.mooring.yaml`` file. A bare name or a mapping is deprecated; removed in 0.8.0.
    proc_dir : str or os.PathLike or None, optional
        Deprecated: the folder a bare name is looked up in; removed in 0.8.0.
    mooring : str or os.PathLike or Mapping, optional
        Deprecated name of *mooring_path*; removed in 0.8.0.

    Returns
    -------
    dict
        The parsed mooring YAML, every key kept as written.

    Raises
    ------
    MooringError
        If the file is missing, not a mapping, or has an ERROR. The exception's
        ``issues`` then holds the WARNINGs too; WARNINGs alone do not raise.
    """
    renamed = "oceanarray.mooring.load(mooring=)"
    mooring_path = _deprecated.resolve_keyword(
        renamed, mooring_path, mooring, required="mooring_path", quiet=True
    )
    old_forms = [renamed] if mooring is not None else []
    if isinstance(mooring_path, Mapping):
        old_forms.append(_deprecated.DICT_GIVEN)
    elif proc_dir is not None:
        old_forms.append("oceanarray.mooring.load(proc_dir=)")
    if old_forms:
        # One warning for the call, the first old form it uses.
        _deprecated.warn(old_forms[0])
    if isinstance(mooring_path, Mapping):
        data = dict(mooring_path)
        dir_name = stem = None
    else:
        path = _resolve_path(mooring_path, proc_dir)
        if not path.exists():
            raise MooringError(f"Mooring config not found: {path}")
        try:
            with path.open() as f:
                data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            raise MooringError(f"YAML parse error in {path}: {e}") from e
        dir_name, stem = path.parent.name, _file_stem(path)
        _resolve_relative_paths(data, path)

    if not isinstance(data, dict):
        raise MooringError("Mooring YAML root must be a mapping")

    issues = _check_data(data, dir_name, stem)
    errors = [i for i in issues if i.level == "ERROR"]
    if errors:
        summary = "; ".join(i.message for i in errors)
        raise MooringError(f"Invalid mooring config: {summary}", issues)
    return data


def load_array(array_path: PathLike) -> dict:
    """Read an array YAML (``*.array.yaml``).

    Parameters
    ----------
    array_path : str or os.PathLike
        The ``*.array.yaml`` file.

    Returns
    -------
    dict
        The parsed array YAML.

    Raises
    ------
    MooringError
        The file is not a YAML mapping.
    """
    with Path(array_path).open(encoding="utf-8") as f:
        data = yaml.safe_load(f)
    if not isinstance(data, Mapping):
        raise MooringError(f"{array_path}: not an array YAML (a YAML mapping)")
    return dict(data)
