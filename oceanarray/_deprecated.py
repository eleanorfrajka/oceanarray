"""Old public names kept for one release, in one table per removal release; each warns when used.

Each table's migration page lists every entry (a test checks it).
"""

from __future__ import annotations

import contextlib
import contextvars
import functools
import sys
import warnings
from collections.abc import Callable, Iterator
from types import ModuleType
from typing import Any, TypeVar

#: The release that removes every name in :data:`RENAMED`, and every module
#: moved during 0.7.
REMOVED_IN = "0.8.0"

#: The release that removes every name in :data:`RENAMED_NEXT`.
REMOVED_IN_NEXT = "0.9.0"

#: The deprecation key for a mooring folder given where a verb takes its mooring_path.
FOLDER_GIVEN = "a mooring folder in place of a verb's mooring_path"

#: The deprecation key for a verb called without a Paths.
NO_PATHS = "a verb called without paths"

#: The deprecation key for a loaded mooring YAML given where its path is taken.
DICT_GIVEN = "a mooring dict in place of a mooring_path"

#: Old dotted name -> what to use instead. A renamed keyword is written
#: ``<function>(<old keyword>=)``; a file location or a call form is described in words.
RENAMED: dict[str, str] = {
    "oceanarray.logger.with_stage_handlers": "oceanarray.logger.StageLog",
    "oceanarray.cli.cmd_animate": "the oceanarray animate command",
    "oceanarray.cli.cmd_concat": "the oceanarray concat command",
    "oceanarray.cli.cmd_export": "the oceanarray export command",
    "oceanarray.cli.cmd_init": "the oceanarray init command",
    "oceanarray.cli.cmd_list": "the oceanarray list command",
    "oceanarray.cli.cmd_plot": "the oceanarray plot command",
    "oceanarray.cli.cmd_process": "the oceanarray process command",
    "oceanarray.cli.cmd_report": "the oceanarray report command",
    "oceanarray.cli.cmd_run": "the oceanarray run command",
    "oceanarray.cli.cmd_stamp": "the oceanarray stamp command",
    "oceanarray.cli.cmd_validate": "the oceanarray validate command",
    "oceanarray.pipeline.sensors.is_record": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.sensors.link_derived": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.sensors.record_name": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.sensors.record_of": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.sensors.sensor_record": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.qc.originator.translate": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.qc.originator.add_mapped": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.qc.originator.entries_text": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.concat.chunks": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.concat.is_site_stack": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.read_mooring.join_raw": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.summary.RunSummary": "nothing public: an internal helper of oceanarray",
    "oceanarray.plotters.flags.adcp_groups": "nothing public: an internal helper of oceanarray",
    "oceanarray.plotters.flags.flagged_rows": "nothing public: an internal helper of oceanarray",
    "oceanarray.analysis.site.bin_means": "nothing public: an internal helper of oceanarray",
    "oceanarray.analysis.derived.InstrumentLevel": "nothing public: an internal helper of oceanarray",
    "oceanarray.analysis.derived.KnockdownRecord": "nothing public: an internal helper of oceanarray",
    "oceanarray.analysis.site.DisplayBins": "nothing public: an internal helper of oceanarray",
    "oceanarray.plotters.primitives.SectionScale": "nothing public: an internal helper of oceanarray",
    "oceanarray.plotters.ts.SigmaContours": "nothing public: an internal helper of oceanarray",
    "oceanarray.readers.nortek.to_canonical_nortek": "nothing public: an internal helper of oceanarray",
    "oceanarray.pipeline.clock.deployment.compute_threshold_sigma_band": "nothing public: an internal helper of oceanarray",
    "oceanarray.config.validation.validate_mooring": "oceanarray.mooring.check",
    "oceanarray.config.validation.check_serials": "oceanarray.mooring.check",
    "oceanarray.export(overwrite=)": "the force= keyword",
    "oceanarray.pipeline.concat.concat_moorings(overwrite=)": "the force= keyword",
    "oceanarray.pipeline.grid.grid_site(overwrite=)": "the force= keyword",
    "oceanarray.pipeline.coordinate.apply_beam_to_enu(lat=)": "the latitude= keyword",
    "oceanarray.pipeline.coordinate.apply_beam_to_enu(lon=)": "the longitude= keyword",
    "oceanarray.pipeline.coordinate.apply_declination_to_enu(lat=)": "the latitude= keyword",
    "oceanarray.pipeline.coordinate.apply_declination_to_enu(lon=)": "the longitude= keyword",
    "oceanarray.pipeline.pressure.compute_adcp_bin_pressure(lat=)": "the latitude= keyword",
    "oceanarray.pipeline.qc.adcp.apply_adcp_seabed_qc(lat=)": "the latitude= keyword",
    "oceanarray.pipeline.qc.adcp.apply_adcp_surface_qc(lat=)": "the latitude= keyword",
    "oceanarray.plotters.spectrum.spectrum_markers(lat=)": "the latitude= keyword",
    "oceanarray.plotters.timeseries.draw_grid_n2(lat=)": "the latitude= keyword",
    "oceanarray.plotters.spectrum.draw_spectrum(lat=)": "the latitude= keyword",
    "oceanarray.plotters.spectrum.draw_grid_rotary_spectrum(lat=)": (
        "the latitude= keyword"
    ),
    "oceanarray.pipeline.attribution": (
        "nothing public: its helpers are internal to oceanarray (bare_doi is "
        "oceanarray.mooring.blocks.bare_doi)"
    ),
    "oceanarray.instruments.nominal_depth": (
        "oceanarray.mooring.instruments.resolve_nominal_depth (which puts the hab "
        "before nominal_depth)"
    ),
    "oceanarray.pipeline.qc.adcp.apply_adcp_seabed_qc(fail_margin_m=)": (
        "nothing: the side-lobe zone follows from the beam angle and cell size, "
        "and the keyword is ignored"
    ),
    "oceanarray.pipeline.qc.adcp.apply_adcp_surface_qc(suspect_margin_m=)": (
        "nothing: the side-lobe zone follows from the beam angle and cell size, "
        "and the keyword is ignored"
    ),
    "oceanarray.mooring.resolve_report_sections(description=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.mooring.resolve_spectrum_markers(description=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.mooring.serial_collision_errors(mooring_config=)": (
        "the mooring= keyword"
    ),
    "oceanarray.mooring.settings_yaml(cfg=)": "the mooring_dict= keyword",
    "oceanarray.mooring.location.parse_latlon(cfg=)": "the mooring_dict= keyword",
    "oceanarray.mooring.location.parse_latlon_with_source(cfg=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.concat.concat(descriptions=)": "the mooring_dicts= keyword",
    "oceanarray.pipeline.concat.concat_moorings(descriptions=)": (
        "the mooring_paths= keyword"
    ),
    "oceanarray.pipeline.qc.load_qc_config(mooring_cfg=)": "the mooring_dict= keyword",
    "oceanarray.reports.MooringReport.generate(cfg=)": "the mooring_dict= keyword",
    "oceanarray.reports.MooringReport.generate(yaml_path=)": (
        "the mooring_path= keyword"
    ),
    "oceanarray.config.parameters.vlabel": (
        "oceanarray.config.labels.registry_label as registry_label(var, prefix=...), "
        "or label_text(ds, var) when you have the data"
    ),
    "oceanarray.config.parameters.vunit": "oceanarray.config.labels.registry_unit",
    "oceanarray.config.unit_tables.var_unit_label": "oceanarray.config.labels.variable_unit_text",
    "oceanarray.plotters.helpers.masked": "oceanarray.pipeline.masking.masked",
    "oceanarray.plotters.helpers.ruled": "oceanarray.mask_flags.STACK_ATTR in ds.attrs",
    "oceanarray.pipeline.masking.Rule": "oceanarray.mask_flags.MaskFlags",
    "oceanarray.pipeline.masking.STACK_ATTR": "oceanarray.mask_flags.STACK_ATTR",
    "oceanarray.pipeline.masking.FLAGGED_VARIABLES": "oceanarray.mask_flags.FLAGGED_VARIABLES",
    "oceanarray.pipeline.masking.FLAG_SOURCES": "oceanarray.mask_flags.FLAG_SOURCES",
    "oceanarray.pipeline.masking.resolve_mask_flags": "oceanarray.mask_flags.resolve_mask_flags",
    "oceanarray.pipeline.masking.to_json": "oceanarray.mask_flags.to_json",
    "oceanarray.pipeline.masking.stack_rule": "oceanarray.mask_flags.resolve_stack_mask_flags",
    "oceanarray.pipeline.masking.combine": "oceanarray.mask_flags.resolve_grid_mask_flags",
    "oceanarray.pipeline.masking.union": "oceanarray.mask_flags.add_mask_flags",
    "oceanarray.pipeline.masking.rule_words": "oceanarray.mask_flags.mask_flags_text",
    "oceanarray.pipeline.read_mooring.header_attrs(cfg=)": "the mooring_dict= keyword",
    "oceanarray.pipeline.stack.mooring_attrs(mooring_config=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.stage1(mooring=)": "the mooring_dict= keyword",
    "oceanarray.stage2(mooring=)": "the mooring_dict= keyword",
    "oceanarray.stage3(mooring=)": "the mooring_dict= keyword",
    "oceanarray.stack(mooring=)": "the mooring_dict= keyword",
    "oceanarray.pipeline.stack.stack_stale_reason(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.stack.people_source_sha256(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.mask_flags.resolve_stack_mask_flags(mooring=)": "the mooring_dict= keyword",
    "oceanarray.mooring.catalog.lookup(mooring=)": "the mooring_dict= keyword",
    "oceanarray.mooring.catalog.catalog_sha256(mooring=)": "the mooring_dict= keyword",
    "oceanarray.mooring.instruments.instrument_entries(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.mooring.save(mooring=)": "the mooring_dict= keyword",
    "oceanarray.pipeline.oceansites.to_oceansites(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.oceansites.to_oceansites(array=)": "the array_dict= keyword",
    "oceanarray.pipeline.oceansites.deployment_code(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.oceansites.platform_code(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.raw_files.resolve_raw_file(mooring=)": (
        "the mooring_dict= keyword"
    ),
    "oceanarray.pipeline.read_mooring.join_raw(mooring=)": "the mooring_dict= keyword",
    "a mooring YAML inside proc_dir/<mooring_name>/": (
        "<yaml_dir>/<mooring_name>.mooring.yaml (yaml_dir of paths.yaml or oceanarray.Paths)"
    ),
    NO_PATHS: (
        "an oceanarray.Paths as the second argument, e.g. oceanarray.run(mooring_path, paths)"
    ),
    FOLDER_GIVEN: "the folder's <mooring_name>.mooring.yaml as mooring_path",
    DICT_GIVEN: "the mooring YAML's path as mooring_path",
    "oceanarray.process(mooring=)": "the mooring_path= keyword",
    "oceanarray.process(mooring_dir=)": (
        "paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.process(mooring_path, paths)"
    ),
    "oceanarray.process(raw_dir=)": (
        "oceanarray.Paths(raw_dir=...) in oceanarray.process(mooring_path, paths)"
    ),
    "oceanarray.process(caldip_dir=)": (
        "oceanarray.Paths(caldip_dir=...) in oceanarray.process(mooring_path, paths)"
    ),
    "oceanarray.run(mooring=)": "the mooring_path= keyword",
    "oceanarray.run(mooring_dir=)": (
        "paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.run(mooring_path, paths)"
    ),
    "oceanarray.run(raw_dir=)": (
        "oceanarray.Paths(raw_dir=...) in oceanarray.run(mooring_path, paths)"
    ),
    "oceanarray.run(caldip_dir=)": (
        "oceanarray.Paths(caldip_dir=...) in oceanarray.run(mooring_path, paths)"
    ),
    "oceanarray.report(mooring=)": "the mooring_path= keyword",
    "oceanarray.report(kind=)": (
        "oceanarray.report_array(array_path, paths) for kind='array', "
        "oceanarray.recovery_table(mooring_path, paths) for kind='recovery', "
        "and no kind= for a mooring's pages"
    ),
    "oceanarray.report(mooring_dir=)": (
        "paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.report(mooring_path, paths)"
    ),
    "oceanarray.report(proc_dir=)": (
        "oceanarray.Paths(proc_dir=...) in oceanarray.report(mooring_path, paths) "
        "or oceanarray.report_array(array_path, paths)"
    ),
    "oceanarray.report(raw_dir=)": (
        "oceanarray.Paths(raw_dir=...) in oceanarray.report(mooring_path, paths)"
    ),
    "oceanarray.report(out_dir=)": (
        "paths.with_mooring(mooring_name, report_dir=...) in oceanarray.report(mooring_path, paths)"
    ),
    "oceanarray.report(report_dir=)": (
        "oceanarray.Paths(report_dir=...) in oceanarray.report(mooring_path, paths)"
    ),
    "oceanarray.report(pdf_dir=)": (
        "oceanarray.report(mooring_path, paths, pdf=True), which writes the PDF beside the pages"
    ),
    "oceanarray.export(mooring=)": "the mooring_path= keyword",
    "oceanarray.export(mooring_dir=)": (
        "paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.export(mooring_path, paths)"
    ),
    "oceanarray.export(out_dir=)": (
        "oceanarray.Paths(export_dir=...) in oceanarray.export(mooring_path, paths)"
    ),
    "oceanarray.export(array=)": (
        "array_path= (a path); for a parsed mapping, "
        "oceanarray.pipeline.oceansites.to_oceansites(array_dict=)"
    ),
    "oceanarray.mooring.load(mooring=)": "the mooring_path= keyword",
    "oceanarray.mooring.load(proc_dir=)": (
        "oceanarray.mooring.load(paths.mooring_path(mooring_name))"
    ),
    "oceanarray.mooring.check(mooring=)": "the mooring_path= keyword",
    "oceanarray.paths.mooring_proc_dir": (
        "oceanarray.Paths(proc_dir=...).mooring_dir(mooring_name)"
    ),
    "oceanarray.paths.raw_mooring_dir": (
        "oceanarray.Paths(raw_dir=...).raw_mooring_dir(mooring_name)"
    ),
    "oceanarray.paths.resolve_report_dir": (
        "oceanarray.Paths(report_dir=...).report_mooring_dir(mooring_name) "
        "(report_dir/<mooring_name>), or paths.with_mooring(mooring_name, "
        "report_dir=folder) for an exact folder such as <mooring_dir>/report"
    ),
    "oceanarray.paths.resolve_pdf_path": (
        "paths.report_mooring_dir(mooring_name), where oceanarray.report(mooring_path, "
        "paths, pdf=True) writes <mooring_name>_report.pdf"
    ),
    "oceanarray.paths.require_current_layout(proc_root=)": "the proc_dir= keyword",
    "oceanarray.paths.require_current_layout(mooring=)": ("the mooring_name= keyword"),
    "oceanarray.paths.stage_output_name(positional arguments)": (
        "keyword arguments: serial=, stage=, tag="
    ),
    "oceanarray.paths.stage_output_name(mooring=)": "the mooring_name= keyword",
    "oceanarray.paths.stage_file(positional arguments)": (
        "keyword arguments: mooring_name=, instrument=, serial=, stage="
    ),
    "oceanarray.paths.stage_file(name=)": "the mooring_name= keyword",
    "oceanarray.paths.product_file(positional arguments)": (
        "keyword arguments: mooring_name=, product="
    ),
    "oceanarray.paths.product_file(name=)": "the mooring_name= keyword",
    "oceanarray.plotters.ts.sigma0_contours": "oceanarray.plotters.ts_panels.draw_ts_contours",
    "oceanarray.plotters.ts.draw_sigma0_contours": (
        "oceanarray.plotters.ts_panels.draw_ts_contours"
    ),
    "oceanarray.plotters.ts.SIGMA_LABEL_EDGE": "oceanarray.plotters.ts_panels.SIGMA_LABEL_EDGE",
    "oceanarray.plotters.ts.SIGMA_LABELS_PER_CONTOUR": (
        "oceanarray.plotters.ts_panels.SIGMA_LABELS_PER_CONTOUR"
    ),
    "oceanarray.plotters.ts.SIGMA_LABEL_SPACING": (
        "oceanarray.plotters.ts_panels.SIGMA_LABEL_SPACING"
    ),
    "oceanarray.plotters.ts.sigma_contour_levels": (
        "oceanarray.plotters.ts_panels.sigma_contour_levels"
    ),
    "oceanarray.plotters.ts.draw_ts_diagram": (
        "oceanarray.plotters.ts.fig_ts_diagram on the opened file, flag_sources= to mark flags"
    ),
    "oceanarray.plotters.ts.draw_stack_ts_diagram": "oceanarray.plotters.ts.fig_ts_diagram",
    "oceanarray.plotters.ts.draw_grid_ts_diagram": (
        "oceanarray.plotters.ts.fig_ts_heatmap (it returns the figure and fills record= with the bounds)"
    ),
    "oceanarray.plotters.ts.draw_ts_by_deployment": "oceanarray.plotters.ts.fig_ts_by_deployment",
    "oceanarray.plotters.ts.draw_ts_points_by_deployment": (
        "oceanarray.plotters.ts.fig_ts_by_deployment(show='points')"
    ),
    "oceanarray.plotters.ts.draw_ts_medians": (
        "oceanarray.plotters.ts.fig_ts_by_deployment(show='medians')"
    ),
    "oceanarray.plotters.site.draw_site_ts": "oceanarray.plotters.ts.fig_ts_profiles",
    "oceanarray.plotters.draw_ts_diagram": (
        "oceanarray.plotters.fig_ts_diagram on the opened file, flag_sources= to mark flags"
    ),
    "oceanarray.plotters.draw_stack_ts_diagram": "oceanarray.plotters.fig_ts_diagram",
    "oceanarray.plotters.draw_grid_ts_diagram": (
        "oceanarray.plotters.fig_ts_heatmap (it returns the figure and fills record= with the bounds)"
    ),
    "oceanarray.plotters.primitives.colorbar_norm": (
        "oceanarray.plotters.colorbars.colorbar_norm"
    ),
    "oceanarray.plotters.primitives.nice_colorbar_bounds": (
        "oceanarray.plotters.colorbars.nice_colorbar_bounds"
    ),
    "oceanarray.plotters.primitives.nice_colorbar_ticks": (
        "oceanarray.plotters.ticks.nice_ticks"
    ),
    "oceanarray.plotters.primitives.unit_colorbar": (
        "oceanarray.plotters.colorbars.unit_colorbar"
    ),
    "oceanarray.config.parameters.COLORBAR_PLOW": (
        "oceanarray.plotters.colorbars.colorbar_norm(percentiles=...)"
    ),
    "oceanarray.config.parameters.COLORBAR_PHIGH": (
        "oceanarray.plotters.colorbars.colorbar_norm(percentiles=...)"
    ),
    "oceanarray.inspect.variables(data=)": "the ds= keyword",
    "oceanarray.inspect.attributes(data=)": "the ds= keyword",
    "oceanarray.pipeline.clock.offsets.split_value(data=)": "the values= keyword",
    "oceanarray.analysis.spectral.select_levels(data=)": "the values= keyword",
    "oceanarray.pipeline.gridders.filters.filter_sigma_tukey(data=)": (
        "the values= keyword"
    ),
    "oceanarray.plotters.primitives.pcolormesh_panel(data=)": "the values= keyword",
    "oceanarray.report(sig_level=)": "the sigma_levels= keyword",
    "oceanarray.report(instruments=)": 'pages=["instruments"]',
    "oceanarray.report(stack=)": 'pages=["stack"]',
    "oceanarray.report(grid=)": 'pages=["grid"]',
    "oceanarray.plotters.current.draw_rose_grid(serial_list=)": "the serials= keyword",
    "oceanarray.plotters.diagnostic.draw_windows(instr_type=)": (
        "the instrument_type= keyword"
    ),
    "oceanarray.reports.MooringReport.generate(outdir=)": "the out_dir= keyword",
    "oceanarray.plotters.current.progressive_vector(dt_s=)": "the dt_seconds= keyword",
    "oceanarray.readers.sbe.repair_sbe_ascii(file_path=)": "the path= keyword",
    "oceanarray.pipeline.raw_files.find_file_tag(filename=)": "the path= keyword",
    "oceanarray.pipeline.clock.offsets.load_mooring_instruments(output_path=)": (
        "the proc_dir= keyword"
    ),
    "oceanarray.pipeline.gridders.rapid_interp.save_climatology(output_path=)": (
        "the out_path= keyword"
    ),
    "oceanarray.plotters.animation.animate_hodograph(output_path=)": (
        "the out_path= keyword"
    ),
    "oceanarray.reports.combine_mooring_pdf(output_path=)": "the out_path= keyword",
    "oceanarray.plotters.draw_microcat_raw(save_path=)": "the out_path= keyword",
    "oceanarray.plotters.draw_aquadopp_raw(save_path=)": "the out_path= keyword",
    "oceanarray.plotters.draw_mooring_timeseries(save_path=)": "the out_path= keyword",
    "oceanarray.pipeline.concat.shown_depths(bins=)": "the which_bins= keyword",
    "oceanarray.instruments.hab_for": (
        "oceanarray.mooring.instruments.resolve_hab (which returns meters, or None)"
    ),
    "oceanarray.location.format_latlon": (
        "oceanarray.mooring.location.latitude_text and longitude_text "
        "(format='decimal', decimals= for ndp=)"
    ),
    "oceanarray.location.format_ddm": (
        "oceanarray.mooring.location.latitude_text or longitude_text"
    ),
    "oceanarray.logger.format_rel_path": "oceanarray.logger.rel_path_text",
    "oceanarray.logger.format_time": "oceanarray.logger.time_text",
    "oceanarray.pipeline.qc.originator.dictionary": (
        "oceanarray.originator_flags.flag_translation"
    ),
    "oceanarray.readers.load_nortek_csv": (
        "oceanarray.readers.read_nortek_csv (path= for file_path=)"
    ),
    "oceanarray.readers.nortek.load_nortek_csv": (
        "oceanarray.readers.nortek.read_nortek_csv (path= for file_path=)"
    ),
    "oceanarray.paths.stage_file": "oceanarray.paths.stage_path",
    "oceanarray.paths.product_file": "oceanarray.paths.product_path",
    "oceanarray.paths.stale_file": "oceanarray.paths.stale_path",
    "oceanarray.pipeline.calibration.caldip_file": (
        "oceanarray.pipeline.calibration.caldip_path"
    ),
    "oceanarray.pipeline.calibration.dips.caldip_file": (
        "oceanarray.pipeline.calibration.dips.caldip_path"
    ),
    "oceanarray.plotters.timeseries.draw_grid_sigma": (
        "oceanarray.plotters.timeseries.draw_grid_potential_density "
        "(reference='sigma0' or 'sigma2'), one call per reference"
    ),
}

#: Old dotted name -> what to use instead, for names deprecated during 0.8.
RENAMED_NEXT: dict[str, str] = {}

_F = TypeVar("_F", bound=Callable[..., Any])
_T = TypeVar("_T")

#: True while oceanarray itself calls a deprecated name on the user's behalf.
_internal: contextvars.ContextVar[bool] = contextvars.ContextVar(
    "oceanarray_internal_call", default=False
)


def message(old: str) -> str:
    """Return the warning text for the deprecated name *old*."""
    removed_in = REMOVED_IN_NEXT if old in RENAMED_NEXT else REMOVED_IN
    return (
        f"{old} is deprecated and is removed in {removed_in}; use {replacement(old)}."
    )


def replacement(old: str) -> str:
    """Return what to use instead of the deprecated name *old*."""
    return RENAMED_NEXT[old] if old in RENAMED_NEXT else RENAMED[old]


def warn(old: str, *, stacklevel: int = 3) -> None:
    """Warn that *old* is deprecated, unless oceanarray is calling it itself.

    Parameters
    ----------
    old : str
        A key of :data:`RENAMED` or :data:`RENAMED_NEXT`.
    stacklevel : int, optional
        Passed to :func:`warnings.warn`; the default points at the caller of the
        function that calls this.
    """
    if not _internal.get():
        warnings.warn(message(old), DeprecationWarning, stacklevel=stacklevel)


def alias(old: str, func: _F) -> _F:
    """Return a function named after *old* that warns, then calls *func*.

    Parameters
    ----------
    old : str
        A key of :data:`RENAMED` or :data:`RENAMED_NEXT`, the full dotted old name.
    func : callable
        The function that replaces it.

    Returns
    -------
    callable
        The deprecated alias.
    """

    @functools.wraps(func)
    def _alias(*args: Any, **kwargs: Any) -> Any:
        warn(old)
        return func(*args, **kwargs)

    _alias.__name__ = _alias.__qualname__ = old.rsplit(".", 1)[-1]
    _alias.__doc__ = (
        f"Deprecated alias of :func:`{func.__module__}.{func.__name__}`; "
        f"removed in {REMOVED_IN_NEXT if old in RENAMED_NEXT else REMOVED_IN}."
    )
    return _alias  # type: ignore[return-value]


def resolve_keyword(
    old: str,
    value: _T | None,
    old_value: _T | None,
    *,
    required: str | None = None,
    quiet: bool = False,
) -> _T | None:
    """Return the argument given under its new keyword or under its old one, warning for the old.

    Parameters
    ----------
    old : str
        A key of :data:`RENAMED` or :data:`RENAMED_NEXT`, ``<function>(<old keyword>=)``.
    value : object or None
        The argument given under the new name (positionally or by keyword).
    old_value : object or None
        The argument given under the old keyword.
    required : str, optional
        The new parameter's name, when the call must give one of the two.
    quiet : bool, optional
        Do not warn for the old keyword: the caller warns once for the whole call.

    Returns
    -------
    object or None
        The argument given; None when neither was given and none is required.

    Raises
    ------
    TypeError
        Both were given, or neither while *required*.
    """
    function = old.partition("(")[0].rsplit(".", 1)[-1]
    keyword = old.partition("(")[2].rstrip("=)")
    if old_value is None:
        if value is None and required is not None:
            raise TypeError(f"{function}() missing required argument: {required!r}")
        return value
    if value is not None:
        raise TypeError(f"{function}() got both {keyword}= and {replacement(old)}")
    if not quiet:
        # Points at the caller of the function whose keyword was renamed.
        warn(old, stacklevel=4)
    return old_value


def keyword_only(
    old: str, order: tuple[str, ...], **renamed: str
) -> Callable[[_F], _F]:
    """Return a decorator that reads old calls of a function whose arguments after the first became keyword-only.

    Old positional arguments are read in their old *order*, and an old keyword as its new
    one, with one warning keyed in :data:`RENAMED` or :data:`RENAMED_NEXT`.

    Parameters
    ----------
    old : str
        The function's full dotted name.
    order : tuple of str
        The new names of the arguments after the first, in their old order.
    **renamed : str
        Old keyword -> new keyword.

    Returns
    -------
    callable
        The decorator.
    """

    def decorate(func: _F) -> _F:
        """Return *func* reading its old calls."""

        @functools.wraps(func)
        def _read_old(*args: Any, **kwargs: Any) -> Any:
            keys = [f"{old}(positional arguments)"] if len(args) > 1 else []
            if len(args) > len(order) + 1:
                raise TypeError(
                    f"{func.__name__}() takes at most {len(order) + 1} arguments"
                )
            moved = [*zip(order, args[1:], strict=False)]
            for old_keyword, new_keyword in renamed.items():
                if old_keyword in kwargs:
                    keys.append(f"{old}({old_keyword}=)")
                    moved.append((new_keyword, kwargs.pop(old_keyword)))
            names = [k for k, _ in moved] + list(kwargs)
            both = sorted({k for k in names if names.count(k) > 1})
            if both:
                raise TypeError(f"{func.__name__}() got multiple values for {both}")
            if keys:
                warn(keys[0])
            return func(*args[:1], **dict(moved), **kwargs)

        return _read_old  # type: ignore[return-value]

    return decorate


def moved_names(
    module: str,
    names: dict[str, Callable[[], object]] | None = None,
    *,
    key: str | None = None,
    moved: ModuleType | dict[str, ModuleType] | None = None,
) -> Callable[[str], object]:
    """Return a module ``__getattr__`` for its deprecated names, each warning once per access.

    *names* (old name -> getter) warn with *key*, default ``<module>.<name>``; a name
    found in *moved* (a module, or old name -> module) warns that it moved there.
    """
    names = names or {}

    def __getattr__(name: str) -> object:
        """Return the object behind the deprecated *name*, warning."""
        # ``from package import name`` also asks hasattr() first: warn on the real access only.
        quiet = sys._getframe(1).f_code.co_name == "_handle_fromlist"
        if name in names:
            if not quiet:
                warn(key or f"{module}.{name}")
            return names[name]()
        new = moved.get(name) if isinstance(moved, dict) else moved
        if new is None or not hasattr(new, name):
            raise AttributeError(f"module {module!r} has no attribute {name!r}")
        if not quiet:
            warnings.warn(
                f"{module}.{name} is deprecated and is removed in {REMOVED_IN}; "
                f"use {new.__name__}.{name}.",
                DeprecationWarning,
                stacklevel=2,
            )
        return getattr(new, name)

    return __getattr__


@contextlib.contextmanager
def internal() -> Iterator[None]:
    """Silence deprecation warnings for names oceanarray itself still calls inside the block."""
    token = _internal.set(True)
    try:
        yield
    finally:
        _internal.reset(token)
