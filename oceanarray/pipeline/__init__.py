"""The pipeline: the verbs' bodies (stages, stack, grid, process, run) and what they compose.

:func:`process` runs stages 1–3 for one mooring from its mooring YAML.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from oceanarray import _deprecated
from oceanarray.exceptions import MooringError, OceanarrayError
from oceanarray.paths import PathLike, Paths

__all__ = [
    "resolve_mooring",
    "process",
    "run",
]

_log = logging.getLogger("oceanarray")


def process(
    mooring_path: PathLike | None = None,
    paths: Paths | None = None,
    *,
    stages: int | str | Iterable[int] = (1, 2, 3),
    serials: Iterable[str] | None = None,
    force: bool = False,
    keep_going: bool | None = None,
    mooring: PathLike | Mapping[str, Any] | None = None,
    mooring_dir: PathLike | None = None,
    raw_dir: PathLike | None = None,
    caldip_dir: PathLike | None = None,
) -> list[Path]:
    """Run stages 1–3 for one mooring and write each stage's files (stack and grid: :func:`oceanarray.run`).

    Parameters
    ----------
    mooring_path : str or os.PathLike
        The ``*.mooring.yaml``.
    paths : oceanarray.Paths
        Stage files in ``paths.mooring_dir(name)``, raw files (stage 1) in
        ``paths.raw_mooring_dir(name)``, caldip results (stage 3; recorded as
        ``caldip_applied``, not yet applied) in ``paths.caldip_dir``.
    stages : int or "all" or iterable of int, optional
        Stages to run, always in order 1, 2, 3.
    serials : iterable of str or None, optional
        Process only these instruments.
    force : bool, optional
        Rewrite existing stage files (stage 1: those newer than their raw file).
    keep_going : bool or None, optional
        None/True: a failed instrument is logged and left out, later stages run on the
        rest, every stage-3 file is ``data_mode = "P"``. False: raise once the stage has
        written what worked.
    mooring : str or os.PathLike or Mapping, optional
        Deprecated name of *mooring_path*; removed in 0.8.0.
    mooring_dir, raw_dir, caldip_dir : os.PathLike, optional
        Deprecated folders, used without *paths*; removed in 0.8.0.

    Returns
    -------
    list of pathlib.Path
        Every stage file of the stages run (written or kept), in stage order.

    Raises
    ------
    oceanarray.exceptions.MooringError
        Bad mooring YAML, a missing folder, no instrument matched, or a failure without *keep_going*.
    ValueError
        *stages* names anything but 1, 2 and 3.
    TypeError
        *paths* is not a Paths, or comes with the deprecated folder keywords.

    Examples
    --------
    >>> import oceanarray as oa
    >>> paths = oa.Paths.from_root("/data/OSNAP")  # doctest: +SKIP
    >>> oa.process(paths.mooring_path("M2_2016"), paths)  # doctest: +SKIP
    """
    wanted = _canonical_stages(stages)
    renamed = "oceanarray.process(mooring=)"
    mooring_path = _deprecated.resolve_keyword(
        renamed, mooring_path, mooring, required="mooring_path", quiet=True
    )
    mooring_dict, _, paths, _ = resolve_verb_call(
        "process",
        mooring_path,
        paths,
        {"mooring_dir": mooring_dir, "raw_dir": raw_dir, "caldip_dir": caldip_dir},
        renamed=[renamed] if mooring is not None else [],
    )
    outcome = _Outcome()
    _process_stages(
        mooring_dict,
        paths,
        wanted,
        outcome,
        serial_list=list(serials) if serials is not None else None,
        force=force,
        keep_going=keep_going is not False,
    )
    return outcome.files


@dataclass
class _Outcome:
    """What a run of stages 1–3 did, filled in as it goes (so a caller sees it after a raise)."""

    files: list[Path] = field(default_factory=list)
    written: list[Path] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)
    failed_serials: dict[str, str] = field(default_factory=dict)
    stage3_failed: bool = False


def resolve_mooring(
    mooring: PathLike | Mapping[str, Any],
    mooring_dir: PathLike | None,
    caller: str = "resolve_mooring",
) -> tuple[dict, Path]:
    """Return a mooring's loaded, validated mooring YAML and its directory.

    Parameters
    ----------
    mooring : str, os.PathLike or Mapping
        The ``*.mooring.yaml``, its folder, or a loaded mooring YAML (needs *mooring_dir*).
    mooring_dir : os.PathLike or None
        The mooring's processed folder.
    caller : str, optional
        The verb, for error messages.

    Returns
    -------
    tuple of (dict, pathlib.Path)
        The mooring YAML (checked by :func:`oceanarray.mooring.load`) and the folder of its stage files.

    Raises
    ------
    oceanarray.exceptions.MooringError
        A dict without *mooring_dir*, a failed check, or a missing folder.
    """
    from oceanarray import mooring as _mooring
    from oceanarray.pipeline.read_mooring import _resolve_description

    if isinstance(mooring, Mapping):
        if mooring_dir is None:
            raise MooringError(
                f"{caller} was given a mooring dict but no mooring_dir=; a dict has "
                "no location for the stage files — pass mooring_dir=."
            )
        # Loading a dict is deprecated; the caller has warned for it.
        with _deprecated.internal():
            mooring_dict, moor_dir = _mooring.load(mooring), Path(mooring_dir)
        # A dict has no file to be relative to: a relative catalog path is taken
        # from where the mooring YAML lives — the real folder of the mooring
        # directory's mooring YAML when it is a link to a file kept elsewhere, else
        # the mooring directory.
        catalog_path = mooring_dict.get("sensor_catalog")
        if catalog_path and not Path(str(catalog_path)).is_absolute():
            mooring_path = (
                moor_dir / f"{mooring_dict.get('name', moor_dir.name)}.mooring.yaml"
            )
            base = mooring_path.resolve().parent if mooring_path.exists() else moor_dir
            mooring_dict["sensor_catalog"] = str((base / str(catalog_path)).resolve())
    else:
        mooring_dict, moor_dir = _resolve_description(
            mooring, mooring_dir, 1, caller=caller
        )
    if not moor_dir.is_dir():
        raise MooringError(f"Mooring directory not found: {moor_dir}")
    return mooring_dict, moor_dir


def resolve_verb_call(  # noqa: C901
    verb: str,
    mooring_path: PathLike | Mapping[str, Any],
    paths: Paths | None,
    old: Mapping[str, PathLike | None],
    to_paths: Callable[[str, Path], Paths] | None = None,
    *,
    renamed: Iterable[str] = (),
) -> tuple[dict, Path, Paths, bool]:
    """Return a verb's mooring YAML, its path, its Paths and whether a dict was given: the verbs' shared step.

    An old form of the call warns once, for the first it uses.

    Parameters
    ----------
    verb : str
        The verb's name, for messages and deprecation keys.
    mooring_path : str, os.PathLike or Mapping
        The verb's *mooring_path*.
    paths : oceanarray.Paths or None
        The verb's *paths*.
    old : Mapping of str to os.PathLike or None
        The verb's old folder keywords, by name.
    to_paths : callable, optional
        ``to_paths(mooring_name, mooring_dir)``; default :meth:`~oceanarray.Paths.from_mooring_dir`.
    renamed : iterable of str, optional
        Deprecation keys of renamed keywords used.

    Returns
    -------
    tuple of (dict, pathlib.Path, oceanarray.Paths, bool)

    Raises
    ------
    TypeError
        *paths* is not a Paths, or comes with an old folder keyword.
    oceanarray.exceptions.MooringError
        The mooring YAML cannot be used, or its folder does not exist.
    """
    from oceanarray import mooring as _mooring

    if paths is not None and not isinstance(paths, Paths):
        raise TypeError(
            f"{verb}() paths must be an oceanarray.Paths, got {type(paths).__name__}"
        )
    given = [k for k, v in old.items() if v is not None]
    if paths is not None and given:
        raise TypeError(
            f"{verb}() got paths and {', '.join(k + '=' for k in given)}; "
            "give every folder in paths"
        )
    is_dict = isinstance(mooring_path, Mapping)
    is_folder = not is_dict and Path(mooring_path).is_dir()
    keys = list(renamed)
    keys += (
        [_deprecated.DICT_GIVEN]
        if is_dict
        else [_deprecated.FOLDER_GIVEN]
        if is_folder
        else []
    )
    keys += [f"oceanarray.{verb}({k}=)" for k in given]
    if paths is None and not given:
        keys.append(_deprecated.NO_PATHS)
    if keys:
        # Points at the caller of the verb.
        _deprecated.warn(keys[0], stacklevel=4)
    if is_dict:
        name = str(mooring_path.get("name", ""))
        where = old.get("mooring_dir") if paths is None else paths.mooring_dir(name)
        mooring_dict, moor_dir = resolve_mooring(mooring_path, where, verb)
        mooring_path = moor_dir / f"{mooring_dict['name']}.mooring.yaml"
        if paths is not None:
            try:
                # The call has warned once already.
                with _deprecated.internal():
                    mooring_path = paths.mooring_path(mooring_dict["name"])
            except MooringError:
                pass  # no yaml_dir: the YAML beside the stage files, as before
    else:
        mooring_path = (
            _mooring.folder_mooring_path(mooring_path, verb)
            if is_folder
            else Path(mooring_path)
        )
        mooring_dict = _mooring.load(mooring_path)
        moor_dir = Path(old.get("mooring_dir") or mooring_path.parent)
    if paths is None:
        if not moor_dir.is_dir():
            raise MooringError(f"Mooring directory not found: {moor_dir}")
        if to_paths is None:
            dirs = {k: v for k, v in old.items() if k != "mooring_dir"}
            paths = Paths.from_mooring_dir(mooring_dict["name"], moor_dir, **dirs)
        else:
            paths = to_paths(mooring_dict["name"], moor_dir)
    return mooring_dict, mooring_path, paths, is_dict


def _process_stages(  # noqa: C901
    mooring_dict: dict,
    paths: Paths,
    wanted: list[int],
    outcome: _Outcome,
    *,
    serial_list: list[str] | None,
    force: bool,
    keep_going: bool,
) -> None:
    """Run *wanted* of stages 1–3, filling *outcome*; raise on failure unless *keep_going*."""
    from oceanarray.logger import StageLog
    from oceanarray.pipeline.stage1 import (
        _attach_reader_logs,
        _detach_reader_logs,
        _stage1_files,
    )
    from oceanarray.pipeline.stage2 import _stage2_files
    from oceanarray.pipeline.stage3 import _stage3_files

    name = mooring_dict["name"]
    moor_dir, caldip_dir = paths.mooring_dir(name), paths.caldip_dir
    for n in wanted:
        with StageLog(name, f"stage{n}", moor_dir) as log:
            log(f"Stage {n} for mooring: {name}")
            if n == 1:
                raw = paths.raw_mooring_dir(name)
                readers = _attach_reader_logs(log.file)
                try:
                    run = _stage1_files(
                        mooring_dict,
                        moor_dir,
                        raw.parent,
                        folder=raw.name,
                        serials=serial_list,
                        force=force,
                        log=log,
                    )
                finally:
                    _detach_reader_logs(readers)
            elif n == 2:
                run = _stage2_files(
                    mooring_dict,
                    moor_dir,
                    serials=serial_list,
                    force=force,
                    exclude=set(outcome.failed_serials),
                    log=log,
                )
            else:
                if caldip_dir is not None:
                    log(
                        "  WARNING: caldip correction requested but not implemented; "
                        "Stage 3 science data is unchanged (see the caldip_applied "
                        "attribute)."
                    )
                # Stage 3 runs over the whole mooring: any failure fails it.
                try:
                    run = _stage3_files(
                        mooring_dict,
                        moor_dir,
                        serials=serial_list,
                        force=force,
                        caldip_dir=caldip_dir,
                        exclude=set(outcome.failed_serials),
                        log=log,
                    )
                except Exception as e:
                    log(
                        f"ERROR: {e}"
                        if isinstance(e, OceanarrayError)
                        else f"ERROR: Stage 3 failed: {e}"
                    )
                    if keep_going:
                        log("  keep_going: no stage-3 files written; carrying on.")
                        outcome.failures.append(f"stage 3: {e}")
                        outcome.stage3_failed = True
                        continue
                    if isinstance(e, OceanarrayError):
                        raise
                    raise MooringError(
                        f"{name}: stage 3 failed (nothing written; see {log.file}): {e}"
                    ) from e
            # One line per file, at DEBUG (shown by `oceanarray -v`).
            written = set(run.written)
            for path in run.files:
                _log.debug(
                    "  stage %d %s: %s", n, "wrote" if path in written else "kept", path
                )
        log(
            f"Stage {n}: {len(run.written)} file(s) written, "
            f"{len(run.files) - len(run.written)} kept (already there; force=True "
            "rewrites)"
        )
        outcome.files += run.files
        outcome.written += run.written
        if run.matched == 0:
            which = f" matching {', '.join(serial_list)}" if serial_list else ""
            raise MooringError(f"{name}: stage {n}: no instrument{which} to process.")
        if run.failed and keep_going:
            log(
                f"  keep_going: stage {n} failed for {len(run.failed)} of "
                f"{run.matched} instrument(s); carrying on without them:\n  - "
                + "\n  - ".join(run.failed)
            )
            outcome.failures += [f"stage {n}: {f}" for f in run.failed]
            for serial in run.failed_serials:
                outcome.failed_serials.setdefault(serial, f"failed in stage {n}")
        elif run.failed:
            raise MooringError(
                f"{name}: stage {n} failed for {len(run.failed)} of {run.matched} "
                f"instrument(s) (the rest were written; see {log.file}):\n  - "
                + "\n  - ".join(run.failed)
            )
    if outcome.failures:
        _log.warning(
            "%s: %d failure(s) left behind by keep_going (see the stage logs):\n  - %s",
            name,
            len(outcome.failures),
            "\n  - ".join(outcome.failures),
        )


def _canonical_stages(stages: int | str | Iterable[int]) -> list[int]:
    """Return *stages* as a sorted list drawn from 1, 2, 3, or raise ValueError."""
    if isinstance(stages, str):
        if stages.lower() != "all":
            raise ValueError(
                f"stages={stages!r}: expected 1, 2, 3, a list of them, or 'all'"
            )
        return [1, 2, 3]
    items = [stages] if isinstance(stages, int) else list(stages)
    bad = [s for s in items if isinstance(s, bool) or s not in (1, 2, 3)]
    if bad or not items:
        raise ValueError(
            f"stages={stages!r}: expected 1, 2, 3, a list of them, or 'all' "
            "(stack and grid are oceanarray.run)"
        )
    return sorted(set(items))


from oceanarray.pipeline._run import run  # noqa: E402  — run composes process
