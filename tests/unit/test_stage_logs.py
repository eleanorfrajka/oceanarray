"""Stage log files: one helper for the stage classes and the verbs, and no import-time level."""

import logging
import shutil
import subprocess
import sys
import warnings
from pathlib import Path

import pytest

import oceanarray as oa

FIXTURES = Path(__file__).parents[1] / "fixtures"
NAME = "dune2_1_2026"


@pytest.fixture
def cruise(tmp_path):
    """A copy of the dune2 mooring with its raw files, in the cruise layout."""
    shutil.copytree(FIXTURES / "proc" / NAME, tmp_path / "proc" / NAME)
    shutil.copytree(FIXTURES / "raw" / NAME, tmp_path / "raw" / NAME)
    return tmp_path


def _file_handlers(logger: logging.Logger) -> list[logging.Handler]:
    return [h for h in logger.handlers if isinstance(h, logging.FileHandler)]


def test_stage_class_writes_its_log_and_detaches(cruise):
    """The deprecated stage 1 class writes its log through StageLog and leaves no handler."""
    from oceanarray.pipeline.stage1 import MooringProcessor

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        proc = MooringProcessor(
            raw_dir=str(cruise / "raw"), proc_dir=str(cruise / "proc")
        )
    assert proc.process_mooring(NAME, force=True)
    assert proc.log_file.parent == cruise / "proc" / NAME / "processing_logs"
    assert f"Processing mooring: {NAME}" in proc.log_file.read_text(encoding="utf-8")
    assert not _file_handlers(logging.getLogger("oceanarray"))
    for name in ("seasenselib", "pycnv"):
        assert not _file_handlers(logging.getLogger(name))


def test_verb_log_keeps_debug_lines(cruise):
    """The stage log keeps DEBUG detail, whatever the console level."""
    paths = oa.Paths(raw_dir=cruise / "raw", proc_dir=cruise / "proc")
    oa.process(
        cruise / "proc" / NAME / f"{NAME}.mooring.yaml", paths, stages=1, force=True
    )
    (log_file,) = (cruise / "proc" / NAME / "processing_logs").glob("*_stage1.log")
    text = log_file.read_text(encoding="utf-8")
    assert "Stage 1 for mooring" in text
    assert "stage 1 wrote" in text  # a DEBUG line
    assert not _file_handlers(logging.getLogger("oceanarray"))


def test_import_leaves_logger_levels_alone():
    """Importing the package and its logger module sets no logger level."""
    code = (
        "import logging, oceanarray.logger, oceanarray.pipeline.stage3;"
        "print(logging.getLogger('oceanarray').level, logging.getLogger().level)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    ).stdout.split()
    assert out == [str(logging.NOTSET), str(logging.WARNING)]


def _stage_log_lines(cruise) -> int:
    logs = (cruise / "proc" / NAME / "processing_logs").glob("*_stage[123].log")
    return sum(len(f.read_text(encoding="utf-8").splitlines()) for f in logs)


def _process_all(cruise):
    paths = oa.Paths(raw_dir=cruise / "raw", proc_dir=cruise / "proc")
    mooring_path = cruise / "proc" / NAME / f"{NAME}.mooring.yaml"
    oa.process(mooring_path, paths, stages=(1, 2, 3), force=True)


def test_user_handler_without_level_keeps_every_stage_log_line(
    cruise, tmp_path_factory
):
    """A handler a user adds with no level does not thin the stage logs."""
    _process_all(cruise)
    expected = _stage_log_lines(cruise)
    other = tmp_path_factory.mktemp("other")
    shutil.copytree(FIXTURES / "proc" / NAME, other / "proc" / NAME)
    shutil.copytree(FIXTURES / "raw" / NAME, other / "raw" / NAME)
    package = logging.getLogger("oceanarray")
    handler = logging.StreamHandler()
    package.addHandler(handler)
    try:
        _process_all(other)
    finally:
        package.removeHandler(handler)
    assert _stage_log_lines(other) == expected
    assert package.level == logging.NOTSET


def test_run_puts_back_the_users_level(cruise):
    """A level the user set on the package logger survives ``oa.run``."""
    package = logging.getLogger("oceanarray")
    package.setLevel(logging.WARNING)
    try:
        paths = oa.Paths(raw_dir=cruise / "raw", proc_dir=cruise / "proc")
        oa.run(cruise / "proc" / NAME / f"{NAME}.mooring.yaml", paths, force=True)
        assert package.level == logging.WARNING
    finally:
        package.setLevel(logging.NOTSET)


def test_log_fn_still_receives_messages(cruise):
    """The deprecated ``log_fn`` callback still gets the package's messages."""
    import xarray as xr

    from oceanarray.pipeline.units import to_canonical_units

    _process_all(cruise)
    (stage1,) = sorted((cruise / "proc" / NAME).rglob("*_stage1.nc"))[:1]
    with xr.open_dataset(stage1) as ds:
        ds = ds.load()
    var = next(v for v in ds.data_vars if ds[v].attrs.get("units") == "degree_Celsius")
    ds[var].attrs["units"] = "degC"
    got: list[str] = []
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        to_canonical_units(ds, log_fn=got.append)
    assert got


@pytest.mark.parametrize("stage", [2, 3])
def test_stage2_and_stage3_classes_write_their_logs(cruise, stage):
    """The deprecated stage 2 and 3 classes log under processing_logs/ and detach."""
    from oceanarray.pipeline.stage2 import Stage2Processor
    from oceanarray.pipeline.stage3 import Stage3Processor

    paths = oa.Paths(raw_dir=cruise / "raw", proc_dir=cruise / "proc")
    mooring_path = cruise / "proc" / NAME / f"{NAME}.mooring.yaml"
    oa.process(mooring_path, paths, stages=tuple(range(1, stage)), force=True)
    cls = Stage2Processor if stage == 2 else Stage3Processor
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        proc = cls(proc_dir=str(cruise / "proc"))
    assert proc.process_mooring(NAME)
    assert proc.log_file.parent == cruise / "proc" / NAME / "processing_logs"
    assert proc.log_file.read_text(encoding="utf-8").strip()
    assert not _file_handlers(logging.getLogger("oceanarray"))
