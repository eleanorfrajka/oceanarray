"""Tests for :mod:`oceanarray.mooring` — the mooring YAML loader."""

from pathlib import Path

import pytest

from oceanarray import mooring
from oceanarray.exceptions import MooringError

FIXTURE = Path("tests/fixtures/proc/dune2_1_2026/dune2_1_2026.mooring.yaml")


def test_load_keeps_every_key() -> None:
    """``load`` returns the parsed mapping with every key as written."""
    data = mooring.load(FIXTURE)
    assert data["name"] == "dune2_1_2026"
    assert data["waterdepth"] == 745
    assert data["latitude"] == "65 43.913"  # kept as the raw string, not parsed
    assert "clamp" in data


def test_load_from_mapping_round_trips_and_warns() -> None:
    """A mapping passed to ``load`` comes back equal (shallow copy, keys kept), with a warning."""
    data = mooring.load(FIXTURE)
    with pytest.warns(DeprecationWarning, match="a mooring dict in place") as w:
        again = mooring.load(dict(data))
    assert len(w) == 1 and w[0].filename == __file__
    assert again == data
    assert again is not data


def test_load_by_name_and_proc_dir_warns() -> None:
    """A bare mooring name resolves against ``proc_dir``, with a warning naming Paths."""
    with pytest.warns(DeprecationWarning, match=r"paths\.mooring_path") as w:
        data = mooring.load("dune2_1_2026", proc_dir="tests/fixtures/proc")
    assert len(w) == 1 and w[0].filename == __file__
    assert data == mooring.load(FIXTURE)


def test_load_and_check_by_their_old_keyword_warn() -> None:
    """``mooring=`` still works, warns once at the caller, and gives the same result."""
    for func in (mooring.load, mooring.check):
        with pytest.warns(DeprecationWarning, match="mooring_path= keyword") as w:
            given_old = func(mooring=FIXTURE)
        assert len(w) == 1 and w[0].filename == __file__
        assert given_old == func(mooring_path=FIXTURE) == func(FIXTURE)


def test_check_a_dict_warns_and_finds_the_same() -> None:
    """``check`` on a loaded mooring YAML warns and reports what the file gives."""
    data = mooring.load(FIXTURE)
    with pytest.warns(DeprecationWarning, match="a mooring dict in place") as w:
        issues = mooring.check(data, dir_name="dune2_1_2026")
    assert len(w) == 1 and w[0].filename == __file__
    assert issues == mooring.check(FIXTURE)


def test_load_missing_file_raises() -> None:
    """A non-existent config raises ``MooringError`` naming the path."""
    with pytest.raises(MooringError, match="not found"):
        mooring.load("tests/fixtures/proc/nope/nope.mooring.yaml")


def test_load_malformed_yaml_raises(tmp_path: Path) -> None:
    """A syntactically invalid YAML file raises ``MooringError``, not a raw YAMLError."""
    bad = tmp_path / "broken.mooring.yaml"
    bad.write_text("invalid: yaml: content: [")
    with pytest.raises(MooringError, match="parse error"):
        mooring.load(bad)


def test_load_missing_required_key_raises_naming_it(mooring_yaml) -> None:
    """A missing required key raises ``MooringError`` and names the key."""
    bad = {"name": "x", "deployment_time": "2026-01-01T00:00"}
    # 'waterdepth' is required and absent.
    with pytest.raises(MooringError, match="waterdepth") as exc:
        mooring.load(mooring_yaml(bad))
    assert any(i.level == "ERROR" for i in exc.value.issues)


def test_check_returns_error_without_raising(mooring_yaml) -> None:
    """``check`` reports the ERROR for the same config and does not raise."""
    bad = {"name": "x", "deployment_time": "2026-01-01T00:00"}
    issues = mooring.check(mooring_yaml(bad))
    errors = [i for i in issues if i.level == "ERROR"]
    assert any("waterdepth" in i.message for i in errors)


def _export_warnings(mooring_yaml, **keys: object) -> list[str]:
    """Return the check messages that name an OceanSITES export key, for the fixture plus *keys*."""
    cfg = {**mooring.load(FIXTURE), **keys}
    return [
        i.message
        for i in mooring.check(mooring_yaml(cfg))
        if "platform_code" in i.message or "deployment_code" in i.message
    ]


def test_export_codes_that_fit_pass_quietly(mooring_yaml) -> None:
    """A platform code without '_' and the deployment month as YYYYMM raise nothing."""
    assert (
        _export_warnings(mooring_yaml, platform_code="DUNE2", deployment_code=202607)
        == []
    )


@pytest.mark.parametrize("code", ["DUNE2_1", 12])
def test_platform_code_with_separator_or_not_text_warns(
    code: object, mooring_yaml
) -> None:
    """'_' is the OceanSITES file-name separator, so a platform code may not hold one."""
    assert any(
        "platform_code" in m for m in _export_warnings(mooring_yaml, platform_code=code)
    )


@pytest.mark.parametrize(
    ("code", "fragment"),
    [
        ("2026-07", "not YYYYMM"),
        (202600, "not YYYYMM"),
        (202613, "not YYYYMM"),
        (202608, "does not match"),
    ],
)
def test_deployment_code_off_pattern_or_month_warns(
    code: object, fragment: str, mooring_yaml
) -> None:
    """The deployment code is YYYYMM and agrees with deployment_time (2026-07-11)."""
    assert any(
        fragment in m for m in _export_warnings(mooring_yaml, deployment_code=code)
    )


def test_missing_deployment_window_warns_not_errors(mooring_yaml) -> None:
    """An absent deployment/recovery time is a WARNING, so the config still loads."""
    cfg = {"name": "x", "waterdepth": 100}
    issues = mooring.check(mooring_yaml(cfg))
    assert not [i for i in issues if i.level == "ERROR"]
    assert any("deployment_time" in i.message for i in issues)
    assert mooring.load(mooring_yaml(cfg))["waterdepth"] == 100


_EGM2_2018 = Path("tests/fixtures/proc/egM2_concat/egM2_2018/egM2_2018.mooring.yaml")


def test_unknown_key_is_an_error(mooring_yaml) -> None:
    """egM2 2018's YAML with one unrecognised top-level key added is refused."""
    import yaml

    cfg = yaml.safe_load(_EGM2_2018.read_text())
    path = mooring_yaml(cfg)
    assert not [
        i
        for i in mooring.check(path)
        if i.level == "ERROR" and "top-level" in i.message
    ]
    cfg["cruise_confidence"] = "report"
    path = mooring_yaml(cfg)
    errors = [i for i in mooring.check(path) if i.level == "ERROR"]
    assert any("Unknown top-level key 'cruise_confidence'" in i.message for i in errors)
    with pytest.raises(MooringError, match="cruise_confidence"):
        mooring.load(path)


def test_density_reference_is_a_known_key(tmp_path) -> None:
    """``density_reference`` is read by the stack, so validate does not call it ignored."""
    path = tmp_path / FIXTURE.parent.name / FIXTURE.name
    path.parent.mkdir()
    path.write_text(FIXTURE.read_text() + "density_reference: 2000\n")
    assert not [i for i in mooring.check(path) if "'density_reference'" in i.message]
    assert mooring.load(path)["density_reference"] == 2000


def test_template_and_comment_keys_are_known() -> None:
    """The template and its field comments stay within ``KNOWN_KEYS`` (no drift)."""
    from oceanarray.mooring import KNOWN_KEYS
    from oceanarray.mooring.write_yaml import _FIELD_COMMENTS

    assert set(_FIELD_COMMENTS) <= KNOWN_KEYS
    assert set(mooring.template("dsX_1_2026")) <= KNOWN_KEYS


def test_template_has_required_keys_and_one_block_per_type() -> None:
    """``template`` returns the skeleton: name set, required keys present, 4 blocks."""
    doc = mooring.template("dsX_1_2026")
    assert doc["name"] == "dsX_1_2026"
    assert "waterdepth" in doc and doc["waterdepth"] is None
    assert [e["instrument"] for e in doc["clamp"]] == [
        "aquadopp",
        "microcat",
        "rbrsolo",
        "ADCP",
    ]


def test_save_matches_init_golden(tmp_path: Path) -> None:
    """``save(template(...))`` reproduces the hand-written ``init`` stub byte-for-byte."""
    golden = Path("tests/fixtures/init_template_golden.yaml").read_text()
    out = mooring.save(mooring.template("dsX_1_2026"), tmp_path / "x.mooring.yaml")
    assert out.read_text() == golden


def test_save_refuses_existing_without_overwrite(tmp_path: Path) -> None:
    """``save`` will not clobber an existing file unless ``overwrite=True``."""
    p = tmp_path / "x.mooring.yaml"
    mooring.save(mooring.template("dsX_1_2026"), p)
    with pytest.raises(FileExistsError):
        mooring.save(mooring.template("dsX_1_2026"), p)
    mooring.save(mooring.template("dsX_1_2026"), p, overwrite=True)  # no raise


def test_save_is_lenient_on_incomplete_draft(tmp_path: Path) -> None:
    """``save`` writes a draft whose required instrument serials are still null."""
    # The template's serials are None — an ERROR for load, a warning for save.
    p = mooring.save(mooring.template("dsX_1_2026"), tmp_path / "x.mooring.yaml")
    assert p.exists()


def test_init_writes_the_optional_blocks_commented_out(
    tmp_path: Path, mooring_yaml
) -> None:
    """The stub carries stack:/grid: commented out; uncommented, they are valid and the defaults."""
    import yaml

    from oceanarray.config import parameters as params
    from oceanarray.pipeline._run import _resolve_settings

    out = mooring.save(
        mooring.template("dsX_1_2026"),
        tmp_path / "x.mooring.yaml",
        optional_blocks=True,
    )
    text = out.read_text()
    assert yaml.safe_load(text).keys().isdisjoint({"stack", "grid"})
    lines = text.splitlines()
    start = lines.index("# stack:")
    uncommented = [
        ln[2:] if i in range(start, start + 7) else ln for i, ln in enumerate(lines)
    ]
    doc = yaml.safe_load("\n".join(uncommented))
    grid_defaults = {
        "pmin": params.GRID_PMIN_DBAR,
        "pmax": params.GRID_PMAX_DBAR,
        "dp": params.GRID_DP_DBAR,
    }
    assert doc["stack"] == {"dt_seconds": params.STACK_DT_SECONDS, "mask_flags": [4]}
    assert doc["grid"] == grid_defaults
    assert _resolve_settings(doc) == {
        "dt_seconds": params.STACK_DT_SECONDS,
        **grid_defaults,
    }
    assert not [
        i
        for i in mooring.check(mooring_yaml(doc))
        if "stack" in i.message or "grid" in i.message
    ]


def _qc_issues(mooring_yaml, **keys: object) -> list[tuple[str, str]]:
    """Return (level, message) for the QC-override findings on the fixture plus *keys*."""
    cfg = {**mooring.load(FIXTURE), **keys}
    return [
        (i.level, i.message)
        for i in mooring.check(mooring_yaml(cfg))
        if any(
            b in i.message for b in ("qc_ranges", "qc_spike", "tilt_qc", "qc_flat_line")
        )
    ]


def test_qc_overrides_as_documented_pass(mooring_yaml) -> None:
    """The documented qc_ranges example and well-formed spike/tilt/flat-line blocks raise nothing."""
    assert (
        _qc_issues(
            mooring_yaml,
            qc_ranges={
                "temperature": {
                    "fail_span": [-2.0, 35.0],
                    "suspect_span": [-1.5, 30.0],
                },
                "tilt": {"suspect_span": [-20, 20], "fail_span": [-30, 30]},
            },
            qc_spike={"pressure": {"suspect_threshold": 10.0, "fail_threshold": 50.0}},
            tilt_qc={"suspect_threshold": 20, "fail_threshold": 30},
            qc_flat_line={
                "pressure": {"suspect_n": 3, "fail_n": 10, "tolerance": 0.001}
            },
        )
        == []
    )


@pytest.mark.parametrize(
    ("keys", "fragment"),
    [
        (
            {"qc_ranges": {"temperature": {"suspect_spn": [0, 1]}}},
            "unknown field 'suspect_spn'",
        ),
        ({"qc_ranges": {"salinity": {"fail_span": [40, 0]}}}, "two increasing numbers"),
        (
            {"qc_ranges": {"salinity": {"fail_span": [0, 40, 1]}}},
            "two increasing numbers",
        ),
        ({"qc_spike": {"pressure": {"fail_threshold": "ten"}}}, "must be a number"),
        ({"qc_flat_line": {"pressure": {"fail_n": 2.5}}}, "whole number"),
        ({"tilt_qc": {"fail": 30}}, "unknown field 'fail'"),
        ({"tilt_qc": [20, 30]}, "must be a mapping"),
        ({"qc_ranges": {"sigma0": {"suspect_span": [20, 30]}}}, "needs a fail_span"),
    ],
)
def test_qc_override_shape_mistakes_are_errors(
    keys: dict, fragment: str, mooring_yaml
) -> None:
    """A misspelt field or malformed value is an ERROR, so load() refuses the mooring YAML."""
    issues = _qc_issues(mooring_yaml, **keys)
    assert any(level == "ERROR" and fragment in msg for level, msg in issues), issues
    with pytest.raises(MooringError):
        mooring.load(mooring_yaml({**mooring.load(FIXTURE), **keys}))


def test_qc_override_unknown_variable_only_warns(mooring_yaml) -> None:
    """A variable outside the registry is a WARNING (likely a typo, but allowed)."""
    issues = _qc_issues(mooring_yaml, qc_spike={"temprature": {"fail_threshold": 5.0}})
    assert [level for level, _ in issues] == ["WARNING"]


def test_pitch_and_roll_qc_ranges_warn_they_are_ignored(mooring_yaml) -> None:
    """Tilt QC is geometric only, so a pitch or roll span is a WARNING, not applied."""
    issues = _qc_issues(mooring_yaml, qc_ranges={"pitch": {"fail_span": [-50, 50]}})
    assert [level for level, _ in issues] == ["WARNING"]
    assert "ignored" in issues[0][1] and "tilt_qc" in issues[0][1]


def test_instrument_level_qc_overrides_are_checked(mooring_yaml) -> None:
    """The same checks run on each instrument entry, naming its serial."""
    cfg = mooring.load(FIXTURE)
    cfg["clamp"][0] = {
        **cfg["clamp"][0],
        "qc_ranges": {"temperature": {"fail_spn": [0, 1]}},
    }
    serial = cfg["clamp"][0]["serial"]
    messages = [i.message for i in mooring.check(mooring_yaml(cfg))]
    assert any(f"instrument {serial}: qc_ranges.temperature" in m for m in messages)


def test_instrument_qc_ranges_inherit_the_mooring_fail_span(mooring_yaml) -> None:
    """A fail_span set at mooring level counts for an instrument that adds only a suspect_span."""
    cfg = mooring.load(FIXTURE)
    cfg["qc_ranges"] = {"sigma0": {"fail_span": [20.0, 30.0]}}
    cfg["clamp"][0] = {
        **cfg["clamp"][0],
        "qc_ranges": {"sigma0": {"suspect_span": [25.0, 28.0]}},
    }
    messages = [i.message for i in mooring.check(mooring_yaml(cfg))]
    assert not [m for m in messages if "needs a fail_span" in m], messages
    del cfg["qc_ranges"]
    messages = [i.message for i in mooring.check(mooring_yaml(cfg))]
    assert any("needs a fail_span" in m for m in messages)


def test_mooring_level_qc_blocks_are_known_keys(mooring_yaml) -> None:
    """qc_spike, tilt_qc and qc_flat_line are read by the QC pass, so not 'unknown'."""
    cfg = {
        **mooring.load(FIXTURE),
        "qc_spike": {},
        "tilt_qc": {},
        "qc_flat_line": {},
    }
    assert not [i for i in mooring.check(mooring_yaml(cfg)) if "Unknown" in i.message]


# ── the caldip: block ───────────────────────────────────────────────────────
_CALDIP_OK = {
    "deployment": {"cruise": "msm142_2026", "cast": "castM4"},
    "recovery": {"cruise": "odb2026", "cast": "castX"},
    "scheme": "standard",
    "override": {"conductivity": {"method": "ramp", "use": "pre"}},
}


def _caldip_issues(mooring_yaml, block: object) -> list[tuple[str, str]]:
    """Return (level, message) for the caldip findings on the fixture with *block*."""
    cfg = {**mooring.load(FIXTURE), "caldip": block}
    return [
        (i.level, i.message)
        for i in mooring.check(mooring_yaml(cfg))
        if i.message.startswith("caldip:")
    ]


def test_a_complete_caldip_block_passes(mooring_yaml) -> None:
    """Both ends, a scheme and an override: no findings, and caldip is a known key."""
    assert _caldip_issues(mooring_yaml, _CALDIP_OK) == []
    assert "caldip" in mooring.KNOWN_KEYS


def test_one_end_alone_passes(mooring_yaml) -> None:
    """A deployment dip with no recovery dip is an ordinary case."""
    assert _caldip_issues(mooring_yaml, {"deployment": _CALDIP_OK["deployment"]}) == []


@pytest.mark.parametrize(
    ("block", "match"),
    [
        ("castM4", "must be a mapping"),
        ({**_CALDIP_OK, "shceme": "standard"}, "unknown key 'shceme'"),
        ({"scheme": "standard"}, "names no cast"),
        ({"deployment": {"cast": "castM4"}}, "deployment must be"),
        ({"deployment": {"cruise": "msm142_2026", "cast": ""}}, "non-empty"),
        ({"deployment": {"cruise": "/tmp", "cast": "castM4"}}, "one folder or file"),
        (
            {"deployment": {"cruise": "msm142_2026", "cast": "../x"}},
            "one folder or file",
        ),
        ({**_CALDIP_OK, "scheme": "kanzow"}, "scheme 'kanzow'"),
        ({**_CALDIP_OK, "override": {"salinity": {}}}, "'salinity' is not one of"),
        ({**_CALDIP_OK, "override": {"temperature": {"mthod": "ramp"}}}, "'mthod'"),
        ({**_CALDIP_OK, "override": {"temperature": {"method": "fit"}}}, "'fit'"),
        (
            {**_CALDIP_OK, "override": {"temperature": {"method": "slope"}}},
            "conductivity only",
        ),
        ({**_CALDIP_OK, "override": {"pressure": {"use": "first"}}}, "'first'"),
        (
            {
                "deployment": _CALDIP_OK["deployment"],
                "override": {"pressure": {"use": "post"}},
            },
            "names a dip the block lacks",
        ),
    ],
)
def test_caldip_shape_mistakes_are_errors(
    block: object, match: str, mooring_yaml
) -> None:
    """Each malformed caldip block is an ERROR naming what is wrong."""
    issues = _caldip_issues(mooring_yaml, block)
    assert issues and all(level == "ERROR" for level, _ in issues), issues
    assert any(match in message for _, message in issues), issues


# ---------------------------------------------------------------------------
# report_sections — optional report sections (B4)
# ---------------------------------------------------------------------------


def test_report_sections_check_accepts_a_valid_block(mooring_yaml) -> None:
    """``grid: [overflow]`` is the one valid optional section today; no ERROR."""
    issues = mooring.check(
        mooring_yaml({"name": "m", "report_sections": {"grid": ["overflow"]}})
    )
    assert not [
        i for i in issues if i.level == "ERROR" and "report_sections" in i.message
    ]


def test_report_sections_check_rejects_unknown_page_and_section(mooring_yaml) -> None:
    """A page with no optional sections, an unknown section, and a non-list each ERROR."""
    bad_page = mooring.check(
        mooring_yaml({"name": "m", "report_sections": {"stack": ["x"]}})
    )
    assert any(
        i.level == "ERROR" and "no optional sections" in i.message for i in bad_page
    )
    bad_section = mooring.check(
        mooring_yaml({"name": "m", "report_sections": {"grid": ["nope"]}})
    )
    assert any(i.level == "ERROR" and "nope" in i.message for i in bad_section)
    bad_shape = mooring.check(
        mooring_yaml({"name": "m", "report_sections": {"grid": "overflow"}})
    )
    assert any(
        i.level == "ERROR" and "list of section names" in i.message for i in bad_shape
    )
    # a non-string (unhashable) section name is an ERROR, not a raise — check() never raises
    bad_type = mooring.check(
        mooring_yaml({"name": "m", "report_sections": {"grid": [["overflow"]]}})
    )
    assert any(i.level == "ERROR" for i in bad_type)


def test_resolve_report_sections_reads_the_mooring_description() -> None:
    """The optional sections come from the mooring YAML's report_sections, else []."""
    assert mooring.resolve_report_sections("grid", {}) == []
    assert mooring.resolve_report_sections(
        "grid", {"report_sections": {"grid": ["overflow"]}}
    ) == ["overflow"]
    # a page the mooring YAML does not list is empty (off)
    assert (
        mooring.resolve_report_sections("grid", {"report_sections": {"stack": ["x"]}})
        == []
    )


def _dune2_text() -> str:
    text = (
        Path(__file__).resolve().parents[1]
        / "fixtures"
        / "proc"
        / "dune2_1_2026"
        / "dune2_1_2026.mooring.yaml"
    ).read_text()
    # The cruise/ship tests exercise the legacy keys (no recovery_* fields); the
    # report fixture carries recovery_cruise/recovery_ship, so strip them here and
    # let each test add them back when it wants the recovered case.
    return "".join(
        line
        for line in text.splitlines(keepends=True)
        if not line.startswith(("recovery_cruise:", "recovery_ship:"))
    )


def _position_warnings(path: Path) -> list[str]:
    return [
        i.message
        for i in mooring.check(path)
        if i.level == "WARNING" and "Position keys" in i.message
    ]


def test_check_warns_on_position_keys_from_different_pairs(tmp_path):
    """seabed_latitude with a plain longitude: lat and lon are read from one pair only."""
    folder = tmp_path / "dune2_1_2026"
    folder.mkdir()
    path = folder / "dune2_1_2026.mooring.yaml"
    path.write_text(
        _dune2_text().replace("latitude: 65 43.913", "seabed_latitude: 65 43.913")
    )
    (message,) = _position_warnings(path)
    assert "seabed_latitude" in message
    assert "longitude" in message


def test_check_is_quiet_on_complete_position_pairs(tmp_path):
    folder = tmp_path / "dune2_1_2026"
    folder.mkdir()
    path = folder / "dune2_1_2026.mooring.yaml"
    path.write_text(_dune2_text())
    assert _position_warnings(path) == []


def _cruise_warnings(path: Path) -> list[str]:
    return [
        i.message
        for i in mooring.check(path)
        if i.level == "WARNING" and "Legacy key" in i.message
    ]


def test_check_warns_on_legacy_cruise_and_ship_of_a_recovered_mooring(tmp_path):
    """dune2 is recovered and gives only ``cruise`` / ``ship``: recovery reads UNK."""
    folder = tmp_path / "dune2_1_2026"
    folder.mkdir()
    path = folder / "dune2_1_2026.mooring.yaml"
    path.write_text(_dune2_text())
    (message,) = _cruise_warnings(path)
    assert "cruise and ship" in message
    assert "recovery_cruise and recovery_ship" in message


def test_check_is_quiet_when_the_recovery_cruise_and_ship_are_given(tmp_path):
    folder = tmp_path / "dune2_1_2026"
    folder.mkdir()
    path = folder / "dune2_1_2026.mooring.yaml"
    path.write_text(
        _dune2_text() + "recovery_cruise: OdB\nrecovery_ship: Odon de Buen\n"
    )
    assert _cruise_warnings(path) == []
