"""Unit tests for oceanarray.validation module."""

from pathlib import Path

import pytest
import yaml

from oceanarray import mooring
from oceanarray.exceptions import MooringError
from oceanarray.mooring.instruments import (
    FROM_HAB,
    instrument_entries,
    resolve_nominal_depth,
)

_FIXTURES = Path(__file__).resolve().parents[1] / "fixtures"
_DUNE2_YAML = (
    Path(__file__).resolve().parents[1]
    / "fixtures"
    / "proc"
    / "dune2_1_2026"
    / "dune2_1_2026.mooring.yaml"
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_VALID_MINIMAL = {
    "name": "dsTest_1_2026",
    "waterdepth": 1200,
    "deployment_time": "2026-05-05T12:00:00",
    "recovery_time": "2026-07-31T14:00:00",
    "instruments": [
        {
            "instrument": "microcat",
            "serial": 7518,
            "nominal_depth": 100,
            "filename": "test_data.cnv",
            "file_type": "sbe-cnv",
        }
    ],
}


def _write_yaml(tmp_path, data):
    # Mirror the real layout <proc>/<name>/<name>.mooring.yaml so the name/directory
    # consistency check sees a matching directory and stays quiet unless a test means
    # to trigger it.
    name = str(data.get("name", "mooring"))
    d = tmp_path / name
    d.mkdir(parents=True, exist_ok=True)
    p = d / f"{name}.mooring.yaml"
    p.write_text(yaml.dump(data))
    return str(p)


def _errors(issues):
    return [i for i in issues if i.level == "ERROR"]


def _warnings(issues):
    return [i for i in issues if i.level == "WARNING"]


# ---------------------------------------------------------------------------
# File-level checks
# ---------------------------------------------------------------------------


def test_validate_missing_file():
    issues = mooring.check("/nonexistent/path/test.yaml")
    assert len(issues) == 1
    assert issues[0].level == "ERROR"
    assert "File not found" in issues[0].message


def test_validate_invalid_yaml(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("invalid: yaml: content: [")
    issues = mooring.check(str(p))
    assert any(i.level == "ERROR" and "YAML parse error" in i.message for i in issues)


# ---------------------------------------------------------------------------
# Required-key checks
# ---------------------------------------------------------------------------


def test_validate_valid_minimal(tmp_path):
    path = _write_yaml(tmp_path, _VALID_MINIMAL)
    issues = mooring.check(path)
    assert _errors(issues) == [], f"Unexpected errors: {_errors(issues)}"


def test_validate_missing_required_key(tmp_path):
    data = dict(_VALID_MINIMAL)
    del data["waterdepth"]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    errs = _errors(issues)
    assert any("waterdepth" in e.message for e in errs), (
        f"Expected waterdepth error, got: {errs}"
    )


def test_validate_missing_multiple_required_keys(tmp_path):
    # Only 'waterdepth' is a required key now (name is present); the absent
    # deployment/recovery times are recommended → WARNINGs, not required-key ERRORs.
    data = {"name": "test"}
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    missing = {
        e.message for e in _errors(issues) if "Missing required key" in e.message
    }
    assert len(missing) == 1
    assert any("waterdepth" in m for m in missing)
    # The deployment window is a recommendation, not a requirement.
    assert any("deployment_time" in w.message for w in _warnings(issues))
    assert any("recovery_time" in w.message for w in _warnings(issues))


def test_directory_key_is_an_error(tmp_path):
    """The 'directory' key is not read: an ERROR naming raw_dir."""
    data = dict(_VALID_MINIMAL, directory="raw/")
    issues = mooring.check(_write_yaml(tmp_path, data))
    assert [e.message for e in _errors(issues)] == [
        "directory is not read; remove it and pass the raw-data root as raw_dir "
        "(--raw-dir)."
    ]


def test_survey_confirmed_keys_are_known(tmp_path):
    """Position tiers and qc_ranges (confirmed against real files) are not 'unknown'."""
    data = dict(
        _VALID_MINIMAL,
        seabed_latitude="65 00.000 N",
        seabed_longitude="010 00.000 W",
        planned_latitude="65 00.000 N",
        planned_longitude="010 00.000 W",
        qc_ranges={},
    )
    issues = mooring.check(_write_yaml(tmp_path, data))
    assert not any("Unknown top-level key" in w.message for w in _warnings(issues))


def test_validate_name_matches_directory(tmp_path):
    """name: equal to its directory (case included) → no name/directory warning."""
    path = _write_yaml(tmp_path, _VALID_MINIMAL)  # helper nests under <name>/
    issues = mooring.check(path)
    assert not [
        w for w in _warnings(issues) if "does not match its directory" in w.message
    ]


def test_validate_name_differs_from_directory_case_only(tmp_path):
    """A directory whose basename differs from name: → WARNING, not ERROR.

    Outputs are named from ``name:``, so a directory that differs (most often a
    copied folder left unrenamed) is a hint, not an error — the files are still
    named from ``name``.
    """
    data = dict(_VALID_MINIMAL, name="dsTest_1_2026")
    d = tmp_path / "dstest_1_2026"  # directory differs by case
    d.mkdir()
    p = d / "dsTest_1_2026.mooring.yaml"
    p.write_text(yaml.dump(data))
    issues = mooring.check(str(p))
    warns = [w for w in _warnings(issues) if "differs from 'name:" in w.message]
    assert len(warns) == 1
    assert "dsTest_1_2026" in warns[0].message and "dstest_1_2026" in warns[0].message
    assert _errors(issues) == []  # warning only — the fixture must stay processable


# ---------------------------------------------------------------------------
# Instrument-level checks
# ---------------------------------------------------------------------------


def test_validate_instrument_alias(tmp_path):
    """instrument='sbe37' is a model alias, not a directory name → ERROR."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "sbe37",
            "serial": 1234,
            "filename": "f.cnv",
            "file_type": "sbe-cnv",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("microcat" in e.message for e in _errors(issues))


def test_validate_nortek_alias_is_error(tmp_path):
    """instrument='nortek' → ERROR suggesting 'aquadopp'."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "nortek",
            "serial": 1234,
            "filename": "f.dat",
            "file_type": "nortek-raw",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("aquadopp" in e.message for e in _errors(issues))


def test_validate_filename_without_file_type(tmp_path):
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {"instrument": "microcat", "serial": 7518, "filename": "data.cnv"}
        # file_type deliberately absent
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("file_type" in e.message for e in _errors(issues))


def test_validate_no_filename_is_warning(tmp_path):
    """Instrument without filename → WARNING (not staged), not ERROR."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {"instrument": "microcat", "serial": 7518, "nominal_depth": 100}
        # no filename
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("not yet staged" in w.message for w in _warnings(issues))
    assert _errors(issues) == []


# ---------------------------------------------------------------------------
# File-type checks
# ---------------------------------------------------------------------------


def test_validate_deprecated_file_type_alias_is_warning(tmp_path):
    """file_type='rbr-hex-oa' is a deprecated alias → WARNING pointing to rbr-hex."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "tr1050",
            "serial": 13875,
            "filename": "13875_recovery.hex",
            "file_type": "rbr-hex-oa",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any(
        "deprecated" in w.message and "rbr-hex" in w.message for w in _warnings(issues)
    ), f"Expected rbr-hex-oa deprecation warning, got: {_warnings(issues)}"
    # Deprecated-but-remappable, so it must not be a hard error.
    assert not any("rbr-hex-oa" in e.message for e in _errors(issues))


def test_validate_sbe_asc_alias_is_warning(tmp_path):
    """file_type='sbe-asc' is a deprecated alias → WARNING pointing to sbe-ascii."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "microcat",
            "serial": 7518,
            "filename": "data.asc",
            "file_type": "sbe-asc",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any(
        "deprecated" in w.message and "sbe-ascii" in w.message
        for w in _warnings(issues)
    ), f"Expected sbe-asc deprecation warning, got: {_warnings(issues)}"


def test_validate_unrecognised_file_type_is_warning(tmp_path):
    """An unknown, non-alias file_type → 'not recognised' WARNING (not an error)."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "microcat",
            "serial": 7518,
            "filename": "data.xyz",
            "file_type": "totally-bogus",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("not recognised" in w.message for w in _warnings(issues))


# ---------------------------------------------------------------------------
# Clock-correction field checks
# ---------------------------------------------------------------------------


def test_validate_clock_fields_one_missing_is_error(tmp_path):
    """Only one of the two clock-comparison timestamps → ERROR."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "microcat",
            "serial": 7518,
            "filename": "data.cnv",
            "file_type": "sbe-cnv",
            "computer_clock_at_recovery": "2026-07-31T14:05:00",
            # instrument_clock_at_recovery deliberately absent
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("must both be present" in e.message for e in _errors(issues))


def test_validate_clock_fields_conflict_with_drift_seconds(tmp_path):
    """Timestamp pair disagrees with clock_drift_seconds by > 1 s → ERROR."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "microcat",
            "serial": 7518,
            "filename": "data.cnv",
            "file_type": "sbe-cnv",
            "computer_clock_at_recovery": "2026-07-31T14:05:30",
            "instrument_clock_at_recovery": "2026-07-31T14:05:00",  # +30 s drift
            "clock_drift_seconds": 999,  # conflicts: computed drift is 30 s
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any("conflicts" in e.message for e in _errors(issues))


# ---------------------------------------------------------------------------
# Serial character checks
# ---------------------------------------------------------------------------


def test_validate_serial_with_special_chars_is_warning(tmp_path):
    """serial='4567*' contains illegal filename characters → WARNING."""
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [
        {
            "instrument": "microcat",
            "serial": "4567*",
            "filename": "data.cnv",
            "file_type": "sbe-cnv",
        }
    ]
    path = _write_yaml(tmp_path, data)
    issues = mooring.check(path)
    assert any(
        "illegal" in w.message.lower() or "stripped" in w.message.lower()
        for w in _warnings(issues)
    )


# ---------------------------------------------------------------------------
# Serial uniqueness / collision checks (fix/serial-uniqueness)
# ---------------------------------------------------------------------------

from oceanarray.mooring.validation import (  # noqa: E402
    _check_serials,
)


def _mk(serial, instrument="microcat"):
    return {"instrument": instrument, "serial": serial}


def test_duplicate_serial_same_type_flags_stage_and_report():
    errs = _errors(_check_serials([_mk("1234"), _mk("1234")]))
    assert len(errs) == 1
    assert "stage NetCDF files AND report pages" in errs[0].message


def test_duplicate_serial_different_type_flags_report_only():
    errs = _errors(_check_serials([_mk("1234", "microcat"), _mk("1234", "sbe56")]))
    assert len(errs) == 1
    assert "per-instrument report pages" in errs[0].message


def test_star_serial_collides_with_its_base():
    # `1234*` and `1234` reduce to the same safe serial — a collision.
    assert len(_errors(_check_serials([_mk("1234"), _mk("1234*")]))) == 1


def test_comma_serial_collides_on_primary_token():
    assert len(_errors(_check_serials([_mk("16430"), _mk("16430, R01-024")]))) == 1


def test_blank_and_missing_serials_are_errors():
    assert _errors(_check_serials([_mk("*")]))  # strips to empty
    assert _errors(_check_serials([{"instrument": "microcat"}]))  # no serial key


def test_reserved_serials_stack_and_grid_are_errors():
    assert _errors(_check_serials([_mk("stack")]))
    assert _errors(_check_serials([_mk("grid")]))


def test_summary_serial_is_not_reserved():
    # summary writes {mooring}_summary_report.html, which collides with nothing.
    assert _check_serials([_mk("summary")]) == []


def test_distinct_star_serials_are_clean():
    # dsG3-style: several `*` serials with distinct bases → no collision.
    entries = [_mk("400115*", "aquadopp"), _mk("9920*", "aquadopp"), _mk("2941")]
    assert _check_serials(entries) == []


def test_star_only_serial_is_marker_warning_not_illegal(tmp_path):
    data = dict(_VALID_MINIMAL)
    data["instruments"] = [{**_VALID_MINIMAL["instruments"][0], "serial": "9920*"}]
    issues = mooring.check(_write_yaml(tmp_path, data))
    assert any("`*` marker" in w.message for w in _warnings(issues))
    assert not any("collide" in e.message for e in _errors(issues))


def test_serial_collision_errors_reads_yaml(tmp_path):
    from oceanarray.mooring import serial_collision_errors

    data = dict(_VALID_MINIMAL)
    data["instruments"] = [_mk("1234"), _mk("1234")]
    msgs = serial_collision_errors(_write_yaml(tmp_path, data))
    assert msgs and "1234" in msgs[0]


def test_process_refuses_colliding_serials_before_writing(tmp_path):
    import pytest

    import oceanarray as oa

    mooring = "dsTest_1_2026"
    mdir = tmp_path / mooring
    mdir.mkdir()
    data = dict(_VALID_MINIMAL)
    data["name"] = mooring
    data["instruments"] = [_mk("1234"), _mk("1234")]
    (mdir / f"{mooring}.mooring.yaml").write_text(yaml.dump(data))

    with pytest.raises(MooringError, match="1234") as info:
        oa.process(
            mdir / f"{mooring}.mooring.yaml",
            oa.Paths(proc_dir=tmp_path),
            stages=2,
            force=True,
        )
    assert "ERROR" in [i.level for i in info.value.issues]
    # Guard fires before any stage output directory is created.
    assert list(mdir.glob("**/*.nc")) == []


def test_case_only_serials_collide_on_case_insensitive_fs():
    # 'Alpha' and 'alpha' are one file on macOS/Windows → a collision.
    assert len(_errors(_check_serials([_mk("Alpha"), _mk("alpha")]))) == 1


def test_stack_key_must_be_boolean(tmp_path):
    import copy

    data = copy.deepcopy(_VALID_MINIMAL)
    data["instruments"][0]["stack"] = "no"
    errors = _errors(mooring.check(_write_yaml(tmp_path, data)))
    assert any("stack=" in e.message for e in errors)
    data["instruments"][0]["stack"] = False
    errors = _errors(mooring.check(_write_yaml(tmp_path, data)))
    assert not any("stack=" in e.message for e in errors)


def test_stacked_entry_without_hab_is_warning(mooring_yaml):
    """A stacked entry with no hab is omitted by the stack, so validate warns."""
    cfg = mooring.load(_DUNE2_YAML)
    for entry in cfg["clamp"]:
        if str(entry["serial"]) == "2941":
            entry.pop("hab")
    warns = [
        w.message
        for w in _warnings(mooring.check(mooring_yaml(cfg)))
        if "hab" in w.message
    ]
    assert len(warns) == 1 and "2941" in warns[0] and "stack: false" in warns[0]


def test_entry_without_hab_is_quiet_when_not_stacked(mooring_yaml):
    cfg = mooring.load(_DUNE2_YAML)
    for entry in cfg["clamp"]:
        entry.pop("hab")
    cfg["clamp"][0]["stack"] = False
    cfg["clamp"][1]["skip"] = True
    assert not [
        w for w in _warnings(mooring.check(mooring_yaml(cfg))) if "'hab'" in w.message
    ]


def test_adcp_resolves_hab_from_hab_bottom_no_warning(mooring_yaml):
    """An ADCP with hab_bottom (downward) resolves its hab, so validate is quiet."""
    cfg = mooring.load(_DUNE2_YAML)
    for entry in cfg["clamp"]:
        if str(entry["serial"]) == "2941":
            entry.pop("hab")
            entry["hab_bottom"] = 100.0  # downward default → hab resolves to this
    assert not [i for i in mooring.check(mooring_yaml(cfg)) if "hab" in i.message]


def test_adcp_missing_orientation_key_is_an_error(mooring_yaml):
    """An ADCP that declares an orientation but lacks the matching hab key is an ERROR."""
    cfg = mooring.load(_DUNE2_YAML)
    for entry in cfg["clamp"]:
        if str(entry["serial"]) == "2941":
            entry.pop("hab")
            entry["orientation"] = "up"  # needs hab_top, which is absent
    errs = [
        e.message
        for e in _errors(mooring.check(mooring_yaml(cfg)))
        if "hab_top" in e.message
    ]
    assert len(errs) == 1 and "2941" in errs[0] and "up" in errs[0]


@pytest.mark.parametrize(
    "extra, n_errors",
    [
        ({}, 1),
        ({"orientation": "downward"}, 1),
        ({"orientation": "down"}, 0),
        ({"skip": True}, 0),
    ],
)
def test_adcp_orientation_is_required(extra, n_errors, mooring_yaml):
    """An ADCP to be processed needs orientation up or down; it is never assumed."""
    cfg = mooring.load(_DUNE2_YAML)
    entry = next(e for e in cfg["clamp"] if str(e["serial"]) == "2941")
    entry.update({"instrument": "ADCP", "file_type": "oceansites", **extra})
    errs = [
        e
        for e in _errors(mooring.check(mooring_yaml(cfg)))
        if "never assumed" in e.message
    ]
    assert len(errs) == n_errors


@pytest.mark.parametrize(
    "angle, n_errors",
    [(20, 0), (25.0, 0), (0, 1), (90, 1), (-20, 1), ("20", 1), (True, 1)],
)
def test_adcp_beam_angle_is_degrees_between_0_and_90(angle, n_errors, mooring_yaml):
    """An optional beam_angle_deg on an instrument entry is a number of degrees in (0, 90)."""
    cfg = mooring.load(_DUNE2_YAML)
    entry = next(e for e in cfg["clamp"] if str(e["serial"]) == "2941")
    entry.update({"instrument": "ADCP", "file_type": "oceansites", "orientation": "up"})
    entry["beam_angle_deg"] = angle
    errs = [
        e
        for e in _errors(mooring.check(mooring_yaml(cfg)))
        if "beam_angle_deg" in e.message
    ]
    assert len(errs) == n_errors


@pytest.mark.parametrize(
    "instrument, file_type, filename, n_errors",
    [
        ("ADCP", "rodb", "nocm3_03_2016_20961_bin*.edt", 0),
        ("ADCP", "rodb", "nocm3_03_2016_20961_bin*", 1),
        ("ADCP", "rodb", "nocm3_03_2016_20961_bin*.lowedt", 1),
        ("microcat", "rodb", "nocm3_03_2016_*.microcat", 1),
    ],
)
def test_wildcard_filename_only_for_rodb_adcp_bins(
    instrument, file_type, filename, n_errors, mooring_yaml
):
    cfg = mooring.load(_DUNE2_YAML)
    entry = next(e for e in cfg["clamp"] if str(e["serial"]) == "2941")
    entry.update(
        instrument=instrument,
        file_type=file_type,
        filename=filename,
        orientation="down",
    )
    errs = [
        e for e in _errors(mooring.check(mooring_yaml(cfg))) if "wildcard" in e.message
    ]
    assert len(errs) == n_errors


def _dune2_with(tmp_path, line, *, drop_hab=False):
    """The dune2 fixture YAML (waterdepth 745) with *line* added to 2941 (hab 425)."""
    text = _DUNE2_YAML.read_text().replace(
        "- serial: 2941\n", f"- serial: 2941\n  {line}\n", 1
    )
    if drop_hab:
        text = text.replace("  hab: 425\n", "", 1)
    d = tmp_path / "dune2_1_2026"
    d.mkdir()
    path = d / _DUNE2_YAML.name
    path.write_text(text)
    return path


def _depth_issues(path):
    """Return (level, message) of the depth-key issues for serial 2941."""
    keys = ("depth is not read", "is stale", "differs from waterdepth - hab")
    return [
        (i.level, i.message)
        for i in mooring.check(path)
        if "2941" in i.message and any(k in i.message for k in keys)
    ]


def test_enrich_depth_matching_the_hab_passes(tmp_path):
    """depth: -(waterdepth - hab), as moordiag's enrich writes it, is no issue."""
    assert _depth_issues(_dune2_with(tmp_path, "depth: -320")) == []


@pytest.mark.parametrize("line", ["depth: -335", "depth: 320"])
def test_stale_enrich_depth_is_a_warning(tmp_path, line):
    """A depth: that no longer matches -(waterdepth - hab) is a WARNING, never read."""
    (issue,) = _depth_issues(_dune2_with(tmp_path, line))
    assert issue[0] == "WARNING" and "is stale" in issue[1] and "-320" in issue[1]


def test_depth_without_a_hab_is_a_warning(tmp_path):
    """With no hab to check it against, depth: is a WARNING saying it is not read."""
    (issue,) = _depth_issues(_dune2_with(tmp_path, "depth: -320", drop_hab=True))
    assert issue[0] == "WARNING" and "depth is not read" in issue[1]


def test_nominal_depth_disagreeing_with_the_hab_is_a_warning(tmp_path):
    """A nominal_depth that differs from waterdepth - hab is a WARNING; the hab wins."""
    path = _dune2_with(tmp_path, "nominal_depth: 335")
    (issue,) = _depth_issues(path)
    assert issue[0] == "WARNING" and "the hab is used" in issue[1]
    entry = next(
        e
        for e in instrument_entries(yaml.safe_load(path.read_text(encoding="utf-8")))
        if str(e.get("serial")) == "2941"
    )
    assert resolve_nominal_depth(entry, 745) == (320.0, FROM_HAB)


@pytest.mark.parametrize("name", ["egM2_2016", "egM2_2018"])
def test_egm2_nominal_depths_agree_with_their_habs(name):
    """egM2 gives both nominal_depth and hab, and they agree: no depth issue."""
    path = _FIXTURES / "proc" / "egM2_concat" / name / f"{name}.mooring.yaml"
    keys = ("depth is not read", "is stale", "differs from waterdepth - hab")
    assert not [i for i in mooring.check(path) if any(k in i.message for k in keys)]


def test_negative_nominal_depth_is_an_error(tmp_path):
    """nominal_depth is positive down: -670.5 (the old depth: spelling) is an error."""
    text = _DUNE2_YAML.read_text().replace(
        "- serial: 2941\n", "- serial: 2941\n  nominal_depth: -670.5\n", 1
    )
    d = tmp_path / "dune2_1_2026"
    d.mkdir()
    (d / _DUNE2_YAML.name).write_text(text)
    found = [i for i in mooring.check(d / _DUNE2_YAML.name) if "negative" in i.message]
    assert [(i.level, "2941" in i.message) for i in found] == [("ERROR", True)]


def test_stale_depth_and_disagreeing_nominal_depth_are_both_reported(tmp_path):
    """Both depth keys wrong: each gets its own WARNING."""
    path = _dune2_with(tmp_path, "depth: -335\n  nominal_depth: 300")
    messages = [m for _, m in _depth_issues(path)]
    assert any("is stale" in m for m in messages)
    assert any("the hab is used" in m for m in messages)


def test_depth_with_a_non_numeric_waterdepth_names_the_waterdepth(tmp_path):
    """With a hab but waterdepth: unknown, the warning says the water depth is not a number."""
    path = _dune2_with(tmp_path, "depth: -320")
    path.write_text(
        path.read_text().replace("waterdepth: 745", "waterdepth: unknown", 1)
    )
    (issue,) = _depth_issues(path)
    assert issue[0] == "WARNING" and "is not a number" in issue[1]


def test_name_differing_from_the_file_name_warns_with_both(tmp_path):
    """dune2 YAML copied as other.mooring.yaml: one WARNING naming the file and name:."""
    path = tmp_path / "other.mooring.yaml"
    path.write_text(_DUNE2_YAML.read_text())
    hits = [i for i in mooring.check(path) if "other.mooring.yaml" in i.message]
    assert [i.level for i in hits] == ["WARNING"]
    assert "name: dune2_1_2026" in hits[0].message


@pytest.mark.parametrize("value", ["0", "-745"])
def test_waterdepth_not_a_positive_number_is_an_error(tmp_path, value):
    """dune2 YAML with waterdepth: zero or negative fails validation."""
    path = tmp_path / _DUNE2_YAML.name
    path.write_text(
        _DUNE2_YAML.read_text().replace("waterdepth: 745", f"waterdepth: {value}", 1)
    )
    errors = [i.message for i in mooring.check(path) if i.level == "ERROR"]
    assert any(m.startswith("waterdepth:") for m in errors)


@pytest.mark.parametrize("value", ["", "unknown"])
def test_a_blank_or_unknown_waterdepth_is_not_an_error(tmp_path, value):
    """A blank (init template) or 'unknown' waterdepth gives no waterdepth ERROR."""
    path = tmp_path / _DUNE2_YAML.name
    path.write_text(
        _DUNE2_YAML.read_text().replace("waterdepth: 745", f"waterdepth: {value}", 1)
    )
    errors = [i.message for i in mooring.check(path) if i.level == "ERROR"]
    assert not any(m.startswith("waterdepth:") for m in errors)
