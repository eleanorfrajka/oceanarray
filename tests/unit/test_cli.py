"""Smoke tests for build_parser() in oceanarray.cli.

build_parser() contains ~600 lines of add_argument calls.  Calling it once
exercises all of them and catches import errors, argparse registration
failures, and missing default values without requiring any file I/O.
"""

import argparse

import pytest

from oceanarray.cli import build_parser


def test_build_parser_returns_argument_parser():
    parser = build_parser()
    assert isinstance(parser, argparse.ArgumentParser)


def test_build_parser_has_expected_subcommands():
    parser = build_parser()
    subparsers_actions = [
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    ]
    assert subparsers_actions, "parser has no subcommands"
    choices = set(subparsers_actions[0].choices.keys())
    for cmd in ("process", "report", "validate", "init", "run"):
        assert cmd in choices, f"subcommand '{cmd}' missing from parser"
    # 'stack' and 'grid' are not subcommands; 'run' builds them.
    assert "stack" not in choices
    assert "grid" not in choices


def test_build_parser_version_action_present():
    parser = build_parser()
    flags = {opt for a in parser._actions for opt in a.option_strings}
    assert "--version" in flags


@pytest.mark.parametrize(
    "args,attr,expected",
    [
        (
            ["process", "mymoor", "--stage", "1", "2", "--proc-dir", "/tmp/p"],
            "stage",
            [1, 2],
        ),
        (
            ["report", "mymoor", "--proc-dir", "/tmp/p", "--pages", "instruments"],
            "pages",
            ["instruments"],
        ),
        (
            ["report", "mymoor", "--proc-dir", "/tmp/p", "--pdf"],
            "pdf",
            True,
        ),
        (
            ["report", "mymoor", "--proc-dir", "/tmp/p"],
            "pdf",
            False,
        ),
        (
            ["report", "mymoor", "--proc-dir", "/tmp/p", "--pdf-dir", "/tmp/pdfs"],
            "pdf_dir",
            "/tmp/pdfs",
        ),
        (
            ["report", "mymoor", "--proc-dir", "/tmp/p"],
            "pdf_dir",
            None,
        ),
    ],
)
def test_build_parser_parses_basic_args(args, attr, expected):
    parser = build_parser()
    ns = parser.parse_args(args)
    assert getattr(ns, attr) == expected


@pytest.mark.parametrize("token", ["stack", "grid", "4"])
def test_process_stage_takes_only_1_2_3(token):
    """'process --stage' runs stages 1-3; anything else is argparse's usage error."""
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["process", "mymoor", "--stage", token])
    assert exc.value.code == 2


def test_run_accepts_shared_report_args():
    """'run' honours the report-redirect args shared with 'report'."""
    parser = build_parser()
    ns = parser.parse_args(
        [
            "run",
            "mymoor",
            "--proc-dir",
            "/tmp/p",
            "--raw-dir",
            "/tmp/r",
            "-o",
            "/tmp/out",
            "--report-dir",
            "/tmp/central",
            "--sig-level",
            "27.5",
            "27.7",
        ]
    )
    assert ns.outdir == "/tmp/out"
    assert ns.report_dir == "/tmp/central"
    assert ns.sig_level == [27.5, 27.7]


@pytest.mark.parametrize("value", ["nan", "inf", "-inf", "north"])
def test_concat_rotate_to_refuses_a_non_finite_angle(value, capsys):
    """``concat --rotate-to`` takes only a finite angle: a usage error, not a traceback."""
    with pytest.raises(SystemExit) as info:
        build_parser().parse_args(
            ["concat", "a", "b", "--name", "x", f"--rotate-to={value}"]
        )
    assert info.value.code == 2
    assert "not a finite angle" in capsys.readouterr().err


def test_concat_rotate_to_accepts_a_finite_angle():
    ns = build_parser().parse_args(
        ["concat", "a", "b", "--name", "x", "--rotate-to", "-30.5"]
    )
    assert ns.rotate_to == -30.5
