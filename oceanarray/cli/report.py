"""``oceanarray report`` — build a mooring's report pages, an array index or a recovery table."""

from __future__ import annotations

import argparse
from pathlib import Path

from oceanarray import logger, paths
from oceanarray.cli._common import (
    _MOORING_HELP,
    _add_dir_args,
    _add_only,
    _add_shared_report_args,
    _folder,
    _mooring_location,
    _resolve_dirs,
    _verb_inputs,
)
from oceanarray.cli._deprecate import DeprecatedAlias
from oceanarray.paths import Paths


def cmd_report(args: argparse.Namespace) -> int:
    """Build a mooring's report pages, an array index or a recovery table, through :func:`oceanarray.report`, :func:`~oceanarray.report_array` or :func:`~oceanarray.recovery_table`.

    Without ``--array``: the mooring summary page, plus ``--instruments``,
    ``--stack`` and ``--grid`` pages (``--all``: all of them and the PDF).
    ``--cruise-table`` adds the recovery table; ``--pdf`` the combined PDF.

    With ``--array``: the positional argument is an ``*.array.yaml`` path and the
    array index linking each mooring's report is built; the other report flags
    are ignored.
    """
    raw_dir, proc_root = _resolve_dirs(args, proc_required=False)
    report_dir = getattr(args, "report_dir", None)
    outdir = getattr(args, "outdir", None)

    if getattr(args, "array", False):
        return _report_array(args, proc_root, report_dir, outdir)

    # Array mode treats the positional as a YAML path, not a mooring name, so the
    # per-mooring layout check applies only here.
    moor_dir = _mooring_location(args)
    all_reports = getattr(args, "all_reports", False)
    serials = args.serials
    do_instruments = all_reports or getattr(args, "instruments", False) or bool(serials)
    do_stack = all_reports or getattr(args, "stack", False)
    do_grid = all_reports or getattr(args, "grid", False)
    want_pdf = getattr(args, "pdf", False) or all_reports

    if getattr(args, "dry_run", False):
        return _report_dry_run(
            args,
            moor_dir,
            outdir,
            report_dir,
            do_instruments,
            do_stack,
            do_grid,
            want_pdf,
        )
    page = _report_pages(
        args, moor_dir, raw_dir, report_dir, outdir, (do_instruments, do_stack, do_grid)
    )
    if page is None:
        return 1
    if want_pdf:
        return _report_pdf(args, moor_dir, page)
    return 0


def _report_array(
    args: argparse.Namespace,
    proc_root: Path | None,
    report_dir: str | None,
    out_dir: str | None,
) -> int:
    """Build the array index of ``--array``; 1 after an error."""
    from ..exceptions import OceanarrayError
    from ..reports import report_array

    if getattr(args, "pdf", False) or getattr(args, "all_reports", False):
        logger.status(
            "error",
            "--pdf is not supported in --array mode; the array index is "
            "HTML-only. Run 'report MOORING --pdf' per mooring instead.",
        )
    if out_dir:
        logger.status(
            "error",
            "-o/--output-dir is ignored in --array mode; the array index "
            "goes to the tree root. Use --report-dir to set it.",
        )
    array_paths = getattr(args, "cli_paths", None) or Paths(
        proc_dir=proc_root or Path(args.mooring).parent, report_dir=report_dir
    )
    try:
        report_array(
            args.mooring,
            array_paths,
            force=args.force,
            bathymetry=getattr(args, "bathymetry", None),
        )
    except OceanarrayError as e:
        logger.status("error", str(e))
        return 1
    return 0


def _report_pages(
    args: argparse.Namespace,
    moor_dir: Path,
    raw_dir: Path | None,
    report_dir: str | None,
    out_dir: str | None,
    pages: tuple[bool, bool, bool],
) -> Path | None:
    """Build the mooring's pages; the summary page, or None after an error."""
    from ..exceptions import OceanarrayError
    from ..reports import recovery_table, report

    do_instruments, do_stack, do_grid = pages
    folder = _folder(moor_dir)
    try:
        mooring_path, paths_ = _verb_inputs(
            args,
            moor_dir,
            "report",
            raw_dir=raw_dir,
            report_dir=report_dir,
            mooring_report_dir=out_dir or (None if report_dir else folder / "report"),
        )
        page = report(
            mooring_path,
            paths_,
            instruments=do_instruments,
            stack=do_stack,
            grid=do_grid,
            serials=args.serials,
            sig_level=getattr(args, "sig_level", None),
            force=args.force,
            skip_existing=getattr(args, "skip_existing", False),
        )
        if getattr(args, "cruise_table", False):
            # The recovery table's default folder is the mooring's own.
            _, table_paths = _verb_inputs(
                args,
                moor_dir,
                "report",
                report_dir=report_dir,
                mooring_report_dir=out_dir or (None if report_dir else folder),
            )
            recovery_table(mooring_path, table_paths, force=args.force)
    except OceanarrayError as e:
        logger.status("error", str(e))
        return None
    return page


def _report_pdf(args: argparse.Namespace, moor_dir: Path, page: Path) -> int:
    """Combine the pages beside *page* into the PDF; 1 if an explicit ``--pdf`` fails."""
    from ..exceptions import OceanarrayError
    from ..reports._verb import _combine_pdf, _resolve_name_and_dir, report_paths

    name, _ = _resolve_name_and_dir(moor_dir, None)
    pdf_dir = getattr(args, "pdf_dir", None)
    where = report_paths(moor_dir, out_dir=page.parent, pdf_dir=pdf_dir)
    try:
        _combine_pdf(name, page.parent, where["pdf"])
    except OceanarrayError as e:
        # An explicit --pdf that cannot be honoured is a failure; a PDF only
        # implied by --all is best-effort, so the HTML result stands.
        logger.status("error", str(e))
        if getattr(args, "pdf", False):
            return 1
    return 0


def _report_dry_run(
    args: argparse.Namespace,
    moor_dir: Path,
    out_dir: str | None,
    report_dir: str | None,
    do_instruments: bool,
    do_stack: bool,
    do_grid: bool,
    want_pdf: bool,
) -> int:
    """Print the pages a report run would write, at the paths it would write them to."""
    from oceanarray import logger
    from oceanarray.reports import report_paths
    from oceanarray.reports._verb import _recovery_path, _resolve_name_and_dir

    from ..exceptions import OceanarrayError

    logger.status("section", f"Report (dry run): {args.mooring}")
    cli_paths = getattr(args, "cli_paths", None)
    try:
        name, _ = _resolve_name_and_dir(moor_dir, None)
        if out_dir is None and cli_paths is not None:
            out_dir = cli_paths.report_mooring_dir(name)
    except OceanarrayError as e:
        logger.status("error", str(e))
        return 1
    where = report_paths(
        moor_dir,
        out_dir=out_dir,
        report_dir=report_dir,
        pdf_dir=getattr(args, "pdf_dir", None),
    )
    print(f"Summary:  {where['summary']}  ({_state(where['summary'])})")
    if do_stack:
        print(f"Stack:    {where['stack']}  ({_state(where['stack'])})")
    if do_grid:
        print(f"Grid:     {where['grid']}  ({_state(where['grid'])})")
    if do_instruments:
        _print_instrument_pages(args, moor_dir, name, where["instrument_dir"])
    if getattr(args, "cruise_table", False):
        table = _recovery_path(name, _folder(moor_dir), out_dir, report_dir)
        print(f"Recovery: {table}  ({_state(table)})")
    if want_pdf:
        print(f"PDF:      {where['pdf']}  (combined from the HTML pages above)")
    return 0


def _state(p: Path) -> str:
    """Return whether *p* already exists, for the listing."""
    return "exists" if p.exists() else "new"


def _print_instrument_pages(
    args: argparse.Namespace, moor_dir: Path, name: str, instrument_dir: Path
) -> None:
    """Print each instrument page a report run would write."""
    from oceanarray.mooring import check_yaml as _mooring
    from oceanarray.mooring.instruments import instrument_entries
    from oceanarray.reports._verb import _resolve_description_file

    mooring_path = _resolve_description_file(moor_dir, _folder(moor_dir), name)
    if not mooring_path.exists():
        return
    # A dry run is a preview — never raise on a half-filled config. Show the
    # validation issues (as `validate` would), then list whatever the file
    # parses to; only a file that is not YAML at all stops the listing.
    mooring_dict = _mooring._parse(mooring_path)
    if mooring_dict is None:
        print(f"  (cannot preview instruments: {mooring_path} is not valid YAML)")
        return
    for issue in _mooring.check(mooring_path):
        print(f"  {issue.level.lower()}: {issue.message}")
    only = {paths.safe_serial(s) for s in args.serials or []}
    for entry in instrument_entries(mooring_dict):
        if not isinstance(entry, dict):
            continue
        serial = paths.safe_serial(entry.get("serial", ""))
        if only and serial not in only:
            continue
        instr_type = entry.get("instrument", "unknown")
        p = instrument_dir / f"{name}_{serial}_report.html"
        print(f"  Instrument {instr_type:12s} s/n {serial:8s}  {p}  ({_state(p)})")


def build_parser(sub: argparse._SubParsersAction) -> None:  # type: ignore[type-arg]
    """Add the ``report`` subcommand to *sub*."""
    p_report = sub.add_parser(
        "report",
        help="Build a mooring's HTML report pages from its processed files.",
        description=(
            "Build the report for one mooring from the files already processed: the\n"
            "summary page, and with --instruments / --stack / --grid (or --all) the\n"
            "per-instrument, stack and grid pages. Reads the stage, stack and grid files;\n"
            "writes HTML into <mooring folder>/report/ (or -o / --report-dir), and with\n"
            "--pdf one A4 PDF. Processes no data. With --array, builds the array index\n"
            "from an <array>.array.yaml instead."
        ),
        epilog=(
            "Examples:\n"
            "  # the summary page\n"
            "  oceanarray report /data/proc/dsG3_1_2026\n"
            "  # every page, and the PDF\n"
            "  oceanarray report dsG3_1_2026 --proc-dir /data/proc --all --pdf\n"
            "  # the year page, with depth contours\n"
            "  oceanarray report /data/proc/MIXSED2026.array.yaml --array \\\n"
            "      --bathymetry /data/GEBCO_2025.nc"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p_report.add_argument("mooring", help=_MOORING_HELP)
    _add_dir_args(p_report, raw_needed=True)
    _add_shared_report_args(p_report)
    p_report.add_argument(
        "--force", action="store_true", help="Overwrite existing report"
    )
    p_report.add_argument(
        "--instruments",
        action="store_true",
        default=False,
        help="Also generate per-instrument HTML pages (slow; skipped by default)",
    )
    p_report.add_argument(
        "--grid",
        action="store_true",
        default=False,
        help="Also generate the gridded-data report page (requires _grid.nc)",
    )
    p_report.add_argument(
        "--stack",
        action="store_true",
        default=False,
        help="Also generate the stacked-data report page with pressure and T time series (requires _stack.nc)",
    )
    _add_only(
        p_report,
        "Generate per-instrument page(s) for these serial number(s) only "
        "(implies --instruments for the listed serials)",
    )
    p_report.add_argument(
        "--all",
        action="store_true",
        default=False,
        dest="all_reports",
        help="Generate all report pages: equivalent to --stack --grid --instruments "
        "--pdf (also builds the combined PDF)",
    )
    p_report.add_argument(
        "--pdf",
        action="store_true",
        default=False,
        help="Combine the generated HTML report pages into a single A4 PDF "
        "({mooring}_report.pdf), in reading order summary → instruments → stack "
        "→ grid.  Requires the 'pdf' extra: pip install oceanarray[pdf].  "
        "Implied by --all.",
    )
    p_report.add_argument(
        "--pdf-dir",
        dest="pdf_dir",
        default=None,
        metavar="DIR",
        help="Write the combined PDF to DIR/{mooring}_report.pdf instead of beside "
        "the HTML pages, so every mooring's PDF collects in one shareable directory "
        "(created if needed).  Only affects PDF placement; still needs --pdf or --all "
        "to build the PDF at all.",
    )
    p_report.add_argument(
        "--array",
        action="store_true",
        default=False,
        help="Treat the positional argument as an array YAML path (name ending "
        ".array.yaml) and generate an array-level HTML index linking all mooring "
        "reports.  --report-dir is the output root for the index.",
    )
    p_report.add_argument(
        "--bathymetry",
        type=Path,
        default=None,
        metavar="FILE",
        help="With --array: a bathymetry file (GEBCO or ETOPO) for the depth contours "
        "on the map.",
    )
    p_report.add_argument(
        "--cruise-table",
        action="store_true",
        default=False,
        dest="cruise_table",
        help="Generate a standalone, print-optimised HTML recovery table for use in "
        "cruise reports (one per mooring: {mooring}_recovery_table.html).",
    )
    p_report.add_argument(
        "-n",
        "--dry-run",
        action="store_true",
        dest="dry_run",
        default=False,
        help="Show which report files would be generated (no files written).",
    )
    p_report.add_argument(
        "--skip-existing",
        action="store_true",
        dest="skip_existing",
        default=False,
        help="Skip any page that already exists, even if its files are newer "
        "(--force always rebuilds).",
    )
    # The short spellings went in 0.6 (family rule: only -o, -n and -v are short);
    # accepted until 0.7.0 with a note.
    for short, dest, new in (
        ("-i", "instruments", "--instruments"),
        ("-g", "grid", "--grid"),
        ("-s", "stack", "--stack"),
        ("-A", "all_reports", "--all"),
    ):
        p_report.add_argument(
            short,
            dest=dest,
            nargs=0,
            action=DeprecatedAlias,
            new=new,
            help=argparse.SUPPRESS,
        )
    p_report.set_defaults(func=cmd_report)
