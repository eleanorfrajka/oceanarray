# Changelog

All notable changes to oceanarray are documented here, one line per change. Upgrading: see
*Upgrading from 0.6.0 to 0.6.1* (`migrating_0_6_1`) and *Upgrading from 0.5 to 0.6* (`migrating_0_6_0`) in the docs.

---

## [Unreleased]

### Changed
- Stack cat figures and the Grid cat sections show every record; the current roses and the Grid cat median profiles still leave out short ones.

### Fixed
- Every report page carries the generated-by footer, including the array pages (#NNN).

---

## [0.7.0] — 2026-12-06

### Breaking changes

What to do for each: *Upgrading from 0.6.2 to 0.7.0* (`migrating_0_7_0`).

- ADCP `seabed_qc`/`surface_qc`: 4 from the side-lobe zone on, else 1. Rerun stage 3 (#177).
- The ADCP beam angle comes from the file or `beam_angle_deg:`, never a default (#178).
- With a hab, depth is `waterdepth - hab`; `depth:` is not read. Rerun stage 1 (#177, #178).
- A negative `nominal_depth` is an error (#177, #178).
- Grid levels are `pmin_dbar`/`pmax_dbar`; defaults in `config.parameters.GRID_*_DBAR` (#162).
- All errors derive from `OceanarrayError`; `StageError` is no longer a `MooringError` (#161).
- Tilt QC is geometric only: `qc_ranges: pitch`/`roll` ignored, no `pitch_qc`/`roll_qc`.
- An unknown top-level mooring-YAML key is an ERROR, was a WARNING (#194).
- `directory:` in a mooring YAML is an ERROR; use `raw_dir` / `--raw-dir` (#194).
- Unmarked stage files are refused; mark them with `oceanarray stamp --declare N` (#194).
- Pre-0.6.1 `InstrDepth`/`serial_number` are no longer read (#194).

### Added

- `oa.Paths` and the paths file (`paths.yaml`): every project folder in one place.
- The CLI takes a `*.paths.yaml` after the command; moorings by name, folder flags override (#179).
- `oceanarray run PATHS --array X.array.yaml` and `--all` (#179).
- `mooring.load_array`; `report_array` finds mooring YAMLs in `yaml_dir` (#179).
- `oa.report_array` and `oa.recovery_table`; `oa.report` builds a mooring's pages only (#176).
- `cruise_source` mooring YAML key, written by stage 1 (#194).
- `institution` mooring YAML key, written by `export` as a global attribute (#194).
- `oceanarray.paths.PathLike` type alias (#192).
- `plotters.colorbars` holds the colorbar helpers; `colorbar_norm(percentiles=)` (#187).
- Docs: developer guide, configuration files and sensor catalog pages (#154, #180, #187).

### Changed

- `run`, `process`, `report`, `export` take `(mooring_path, paths)`; the CLI is unchanged.
- Figures hide values by the `mask_flags` rule (default 4); suspect values show. Rerun reports (#155).
- Mask-flag helpers are in `oceanarray.mask_flags`, flag vocabulary in `originator_flags` (#163, #196).
- Public path arguments accept any `os.PathLike` (#195).
- Input problems raise `ReaderError` or `MooringError` (`OceanarrayError`, still `ValueError`) (#161).
- Data problems are logged WARNINGs, not `UserWarning`s (#160).
- An unreadable file or header is skipped with a WARNING naming it (#159).
- A missing processing folder or mooring YAML raises `MooringError`, no longer returns `None` (#159).
- Importing oceanarray no longer sets the `oceanarray` logger to DEBUG (#181).
- Mooring check: warns on a clock correction 120 s off the median; errors on non-numeric ones (#157).
- All mooring YAML code is in `oceanarray.mooring` (incl. `blocks`, `catalog`) (#166).
- Clock tools moved to `oceanarray.analysis.clock` (#158).
- Depth/pressure conversion moved to `physics`, ADCP bin geometry to `readers.adcp_geometry` (#164).
- `changed_attr` moved to `writers.dtypes`; plain modules no longer define `__all__` (#165).
- `stage_file`, `product_file`, `stage_output_name` take `mooring_name=`; later arguments keyword-only.
- Messages and docs say "mooring YAML", not "description".
- One T-S figure, `fig_ts_diagram`, for instrument and stack pages; suspect values stay marked (#191).
- One `fig_ts_by_deployment(show=)` for outlines, points or medians (#191).
- T-S figures built from `plotters.ts_panels`; σ labels follow the lines (#187).
- T-S figures share `ts_axes`; thin solid σ contours behind the data; `BrBG` oxygen panel (#189).
- `draw_ts_contours` takes `linewidth=`; `square_axes_grid` takes `right_in=` (#189).
- Colorbars get end arrows only where the data pass the color limits (#189, #193).
- Velocity sections use `RdBu_r` with one ± limit at the 2nd/98th percentile (#193).
- Direction scales tick on compass steps; `plotters.ticks.nice_ticks` gives round ticks (#193).
- Report lines: butt ends, miter corners; `plot_ts_profiles` loses `solid_capstyle=` (#190).
- Developer checks: `lint-imports`, doctests, a C901 limit, no deprecated imports (#156, #175).

### Deprecated

Each old name warns until 0.8.0.

- The verbs' folder keywords, a folder or dict for the YAML, and calls without `paths`.
- `paths` module functions (`mooring_proc_dir`, `resolve_report_dir`, …): use `Paths` methods.
- Thirty keywords renamed: `mooring_path=`, `array_path=`, `mooring_dict=`, `mooring=` (#174).
- `report(kind=)`: use `report_array` or `recovery_table` (#176).
- `export`, `concat_moorings`, `grid_site`: `overwrite=` is `force=` (#180).
- `oceanarray validate --strict` is `--fail-on-warnings` (#180).
- `data=` is `ds=` or `values=`; `lat=`/`lon=` are `latitude=`/`longitude=` (#180, #195).
- Path keywords are `out_path=`, `out_dir=` (also `generate(outdir=)`), `path=` or `proc_dir=` (#195).
- Abbreviated keywords spelled out (`serials=`, `instrument_type=`, `dt_seconds=`) (#195).
- Functions named for what they return: `resolve_hab`, `*_text`, `flag_translation`, … (#195).
- Functions returning a file's path end in `_path` (`stage_path`, `product_path`, …) (#197).
- `oa.report(pages=[...])` and `oceanarray report --pages` name the pages to build (#195).
- `report(sig_level=)` is `sigma_levels=`; `shown_depths(bins=)` is `which_bins=` (#195).
- Internal names start with `_` (`pipeline.attribution`, `cli.cmd_*`, 25 helpers) (#180).
- `instruments.nominal_depth` is `mooring.instruments.resolve_nominal_depth`, hab first (#178).
- ADCP QC `fail_margin_m=`/`suspect_margin_m=` are ignored (#177).
- `draw_ts_*` are `fig_ts_*`; `plotters.site.draw_site_ts` is `plotters.ts.fig_ts_profiles` (#191).
- `draw_grid_sigma` is `draw_grid_potential_density` (σ0 or σ2, from T and S) (#197).
- 0.6.2 `pipeline.masking` names: import them from `oceanarray.mask_flags` (#196).
- `pipeline.attribution.union` is `merge_people` (#196).
- σ-contour helpers moved to `plotters.ts_panels`; `COLORBAR_PLOW`/`PHIGH` (#187).
- Colorbar helpers from `plotters.primitives`: import from `plotters.colorbars` (#187).
- `plotters.site.symmetric_limit` moved to `plotters.helpers` (#193).
- `vlabel`, `vunit`, `var_unit_label`: use `config.labels` (#185).
- `logger.with_stage_handlers`: use `StageLog` as a `with` block (#181).
- `plotters.helpers.masked` and `ruled` are back as aliases.

### Fixed
- `check`: WARNING when `name:` is not the file name; ERROR for a `waterdepth` of 0 or less (#198).
- `write(chunks=)` raises `ValueError` for a key that is not a dimension of the dataset (#198).
- The stack lists a one-sample instrument in `instruments_slower_than_step` (#198).
- Concat keeps an attribute that is NaN in each deployment once (#198).
- Current roses warn on velocity not in m s-1; `draw_grid_n2` warns when given no latitude (#198).
- The CLI draws with the `Agg` matplotlib backend unless `MPLBACKEND` is set (#198).
- An invalid `stack: mask_flags` no longer stops the deployment and instrument pages (#196).
- A site stack grids when its `HEADING` carries `PRES` attributes (#188).
- Instrument page shows integer analog channels (#186, Jonathan Mette).
- Figure labels and captions show the data's unit, not the registry's (#185).
- `oceanarray stamp` on a missing file reports it instead of creating it (#161).
- Page pressure ranges follow the mooring's `stack: mask_flags` (#156).
- Clock: an `unknown` or empty recovery reading is a warning; that drift is not corrected (#157).
- Clock table: correction sign as applied; not-read instruments listed; caption fixed (#157).
- Stage-2 history says "clock corrected" only when it was, otherwise why not (#157).
- `clock_offset` is written only when non-zero. Rerun stage 2 to update files (#157).
- Mooring YAML template: `clock_offset` comment (#157).

### Removed

- `config.parameters.QC_BAD_FLAGS`: figures mask by `mask_flags` (`pipeline.masking.masked`).
- `draw_adcp_progressive_vector(percent_good_qc_var=)`.
- Unused: `draw_knockdown_pressure`, `worst_flags`, `product_glob`, `REQUIRED_KEYS`, `RODB_EXTENSIONS`.
- Unused constants `INSTRUMENT_COLORS`, `FIGURE_SIZE_TALL`, `SIGMA_CONTOUR_LEVELS`.
- Four undefined names in `oceanarray.legacy.__all__` (#194).
- Names renamed in 0.6.0 (`oceanarray.parameters`, `validate_mooring_yaml`, …) (#194).
- Stage classes (`MooringProcessor`, …) and `process(name, stage, ...)`: use `process`, `run` (#194).
- `process --stage stack|grid` and the CLI spellings renamed in 0.6.0 (#194).
- `log_fn=`, `logger.enable_logging`/`disable_logging`, `grid(slope_angle=)` (#194).

---

## [0.6.2] — 2026-11-21

### Changed

- Tests: the `needs_seasenselib` and `integration` markers are removed (seasenselib is a core dependency); CI installs the built wheel and opens its data files.

### Fixed

- Stack: an ADCP bin's `instrument_depth` is its own (the head's depth ∓ range), not the head's; bins at or above the surface are left out. Restack to apply.
- Stack: a current meter imported with east/north velocity only gets `current_speed` and `current_direction` (named in their `comment`).
- Stack and stage pages: tilt lines at the stored QC limits, else `QC_TILT` (30°/50°, not 20°/30°); the scatter panel is blank without pitch or roll.
- Deployment page: the Aquadopp speed profile leaves out a level with no speed; the rose grid takes at most four bins per ADCP.
- Stack cat page: an ADCP is a median line and middle-50 % band per deployment; roses and flags show three bins per ADCP; bins above the surface go.
- Stack cat page: every flag bar has one height; ADCP bins left out are named as one range per deployment.
- Flag strip: bars half as tall; an ADCP is one panel at its head (its pressure once, per-bin variables a row per bin shown); collapsed on the Stack cat page.
- `validate` knows `density_reference`.

---

## [0.6.1] — 2026-11-20

### Added

- ADCP import: `file_type: oceansites` reads originator ADCP profiles (`TIME × BINDEPTH`) as one ADCP on `(time, N_BINS)`, with their bin pressures; "MT" files as `thermistor`.
- ADCP import: `file_type: rodb` reads per-bin `.edt` files from one `filename: <name>_bin*.edt` pattern as one ADCP; other file types refuse a wildcard matching several files.
- `oceanarray concat` / `oa.concat` join a site's stacks by depth and grid them (`<site>_stackcat.nc`, `<site>_gridcat.nc`), each with a report page (#135).
- The Grid cat page rotates velocity to the record-mean flow, or to `concat --rotate-to DEG` / `generate_gridcat_page(rotate_to=)`.
- Year page for an array: moorings by `subarray:`, deployed and recovered dates with cruises and ships, instruments by function; `--bathymetry FILE` adds GEBCO or ETOPO contours.
- Report pages: a Processing history table from `history`, Expand all / Collapse all, a link to the *Mooring description* (YAML); `OCEANARRAY_FIGURE_SOURCE=0` drops figure `source:` lines.
- Grid page: σ0 and σ2 sections over the full column; `spectrum_markers:` in the mooring YAML adds periods to the spectra.
- `stack: mask_flags` (default 4; `--mask-flags`): what the stack pages hide and the grid leaves out, recorded as `stack_mask_flags`.
- Originator flags are translated by meaning into `<var>_qc_originator_mapped`, shown beside ours on the report pages; flag 5 `value_changed` marks a value their QC modified.
- Each QC'd variable gets `processing_level` (OceanSITES reference table 3); interpolated pressure records its inputs' flags in `pressure_source_flags`.
- Every file names the oceanarray that wrote it (`oceanarray_version`) and its units changes (`units_converted`); `writers.write(chunks=)` sets chunk lengths (#135).
- Products keep their sources (`source_*`, originator files with SHA-256, `originator_*`); `citation` and `license` are the sources' own, also in the OceanSITES export (#141).
- Stacks record the settings that built them in `deployment_settings` (#134); `run` keeps a stack and grid that are still current and says why it rebuilds.
- Mooring YAML: `people:` and `source:` blocks fill in what data files lack; `<field>_source` is written beside waterdepth, times and position (#135).
- One OG1-style sensor record per instrument (`SENSOR_<type>_<serial>`) with its calibration; `sensor_catalog:` adds models and NERC vocabularies by serial (#141).
- An imported file's variable attributes go on its sensor record (`originator_<variable>_<attribute>`); a recomputed salinity keeps the originator's as `salinity_originator` (#141).
- Stage 2 warns when a record starts well after deployment or ends well before recovery (more than 5 % of the planned window).

### Changed

- OceanSITES positions (`BINDEPTH`, `DEPTH`, `PRES`, `INSTRDEPTH`) outside the file's valid range read as missing, counted in `history`.
- Output attributes: velocity, speed and direction from the variable registry (key `current_speed`); units `degree`; global-attribute numbers `float32` / `int32`.
- `history` has one dated entry per step, saying what was done, in every stage, the stack, `concat` and `grid`.
- Logging: progress goes to stderr (one line per step), `oceanarray -q` / `-v` set the level, and each run ends with a warning summary (`processing_logs/<name>_summary.json`).
- Deployment page: instrument summary first, instruments by nominal depth and HAB, QC summary only for variables not all good, captions in words.
- Instrument page: a header (type, serial, depths, times, sampling, originator's file linked); figures mark the worse of both flag sets; processing details collapsed.
- Stack page: lines named at their ends, roses on one ring scale, captions built from the file; no clock check when every instrument was imported (#141).
- Grid page: captions built from the file; sections share scales and mark instrument pressures; roses, hodographs and spectra pick levels by coverage.
- T-S figures plot potential temperature θ against practical salinity, labelled "Salinity (PSU)", with σθ contours at a round interval.
- Spectra mark M2, K1 and the inertial period only by default (1.8 d, 4 d and 9 min removed); add others with `spectrum_markers:`.
- "Particle trajectories" are progressive vector diagrams (`draw_*_progressive_vector`; old `*_trajectories` / `draw_grid_trajectory` names kept as aliases).
- Minimum matplotlib raised to 3.10.

### Deprecated

- `log_fn=` on `to_canonical_units`, `interpolate_pressure`, the ADCP-QC functions and the other transforms — configure logging instead (removed in 0.7.0).
- `oceanarray.logger.enable_logging` / `disable_logging` — set `logging.getLogger("oceanarray").disabled` or use `logging.disable` (removed in 0.7.0).

### Breaking changes

What to do for each: *Upgrading from 0.6.0 to 0.6.1* (`migrating_0_6_1`).

- An ADCP without `orientation: up|down` is refused (`validate` error, stage 1); there is no `down` default.
- `InstrDepth` is now `instrument_depth` (m, from `nominal_depth`, else water depth − HAB; the YAML `depth` key is not read).
- `serial_number` is now `instrument_serial`, always text; the stack's `serial` stays the per-level key. Older stage files are read under the new names.
- Positions (`latitude`, `longitude`, `waterdepth` …) are numbers, not text, and left out when absent; `deployment_time` / `recovery_time` are ISO 8601 UTC with `Z`.
- `valid_min` / `valid_max` are written only where a physical limit is known, no longer from the gross-range limits.
- Tilt QC flags velocity on the geometric tilt at `QC_TILT` 30° / 50°, even where `pitch_qc` / `roll_qc` exist; their gross-range flags no longer reach velocity.
- Raw Sea-Bird stage files hold one `SENSOR_<type>_<serial>` record, not `SENSOR_TEMP_` / `_CNDC_` / `_PRES_<serial>`; no stage file carries `sample_interval_seconds`.
- Stacks write σ0 as `sea_water_sigma_theta`, σ1…σ4 with no standard name, long names `σ₀` … `σ₄`; magnetic-north velocity and direction carry no standard name.
- The stack keeps every value with both flag sets; suspect (3) is shown and gridded by default (`mask_flags: [3, 4]` keeps the old way); no flag variable reads 0, missing 9 (int8).
- Interpolated pressure never uses an input flagged 4 or 9; such times are missing (9).
- Grids keep velocity flagged 3 unless `mask_flags` says otherwise; current speed and direction come from the gridded east and north velocity.
- Site grids no longer record `slope_angle_deg` (use `--rotate-to`); `site.slope_components` is `site.rotated_components`, `SLOPE_STEADINESS_MIN` is `ROTATION_STEADINESS_MIN`.
- The year page ignores the array YAML's cruise, ship, dates, positions, water depths, `vocab` and `bathymetry` (one warning names them); `line:` is now `subarray:`.

### Fixed

- OceanSITES reader: a variable without a `standard_name` gets the registry's, not an empty one; one on a second dimension is refused by name, not a bare `ValueError`.
- `oceanarray plot` and `process --plot` no longer leave the report style set for later figures in the same Python session.
- Rose pages no longer warn of a missing declination when the originator rotated to true north.
- Knockdown figures, the velocity-profile seabed line and the Overflow near-bottom level convert depth to pressure (they read metres as dbar); they and N² warn without a position.
- σθ contours on T-S figures are computed from θ at the mooring position (were in-situ temperature at 0° N 0° E).
- A grid's current direction is no longer interpolated across 0/360° (it pointed the wrong way between a 355° and a 5° instrument).
- `stage2_source_sha256` is the full SHA-256, not its first 8 digits (#135).
- The stack time axis keeps a last step that falls exactly on the recovery time (#135).

---

## [0.6.0] — 2026-11-15

### Added

- `import oceanarray as oa` gives the verbs: `oa.mooring`, `read`, `read_mooring`, `stage1`–`stage3`, `process`, `stack`, `grid`, `run`, `write`, `write_mooring`, `report`, `export`, loaded on first use (#114, #115, #117, #118).
- `oceanarray.mooring`: one loader for the mooring description (`load`, `check`, `template`, `save`) and `oa.MooringError` (#114).
- Pure stages over datasets: `stage1`, `stage2`, `stage3`, `stack`, `grid`, with `read_mooring` / `write_mooring` for the files (#115, #117).
- `oceanarray.readers`: one package reading a raw file by its content, not its suffix (#115).
- `processing_stage` marker on every stage file, and `oceanarray stamp` to mark files written before it (#117, #123).
- `oceanarray.process` runs stages 1–3; `oceanarray.run` adds the stack, grid and (with `report=True`) the report (#118).
- `keep_going` (on by default): a failed instrument is logged and left out, and the products record it (`instruments_omitted`, `keep_going_failures`, `source_stage`) (#118).
- Optional `stack:` (`dt_seconds`) and `grid:` (`pmin`, `pmax`, `dp`) blocks in the mooring description (#118).
- `oceanarray.report` / `report_paths`; the report finds the mooring's folder wherever its description is (#118).
- The CLI takes a mooring as its `*.mooring.yaml`, its folder, or a name with `--proc-dir`; `--only` selects instruments (#118).
- `data_mode = "P"` on every stage-3, stack and grid file (#118).
- An interpolated pressure records its source files (name, SHA-256, time); stage 3 warns when they have changed (#118).
- OceanSITES 1.4 export: `oceanarray export` / `oa.export` write deployment files and gridded (`GRD`) files (#122).
- `platform_code` and `deployment_code` in the mooring description, for the OceanSITES file names (#122).
- Calibration dips, read and reduced but not yet applied: `read_caldip_cast`, the `caldip:` block, `caldip_ends`, `reduce_dip` (#125, #126, #127).
- Pressure in `kPa` and the OOI ERDDAP unit spellings; `units_override` can carry a `reason` (#129).
- `report_sections` in the mooring YAML turns on optional report sections, e.g. `{grid: [overflow]}` (#130).
- Reports of moorings built from imported OceanSITES / RODB files: no failed panels, a "Current meter" label, a timing table that fits (#130).
- `n_records_without_time`: every reader drops records with no time and counts them (#128, #131).
- `location.parse_coordinate` (#132).
- A migration page, *Upgrading from 0.5 to 0.6* (#118).

### Changed

- Stack: default step 3600 s (was 60 s); each instrument takes its nearest sample within ±dt/2, no time interpolation, on a time axis of whole steps; to keep 60 s, set `stack: {dt_seconds: 60}` (#133).
- Report mastheads (mooring, stack, grid, recovery table) come from one fact list: four cruise/ship fields, positions in degrees and decimal minutes, durations in months over 6 months, instruments counted by type (#132).
- An instrument's `hab` is filled from `hab_bottom` / `hab_top` by its `orientation`, for clamp and inline entries alike (#131).
- `oceanarray process` carries on past a failed instrument and exits 0; `--strict` stops at the first failure (#118).
- A usage error exits 2 with an `ERROR:` line; a processing failure exits 1 (#123).
- `oceanarray validate` takes a mooring like the other commands and gains `--strict` (#123).
- Every command's help says what it reads and writes, with examples; renamed flags are accepted with a note until 0.7.0 (#118, #123).
- The CLI is a package, `oceanarray.cli`, one module per command; `python -m oceanarray` runs it (#118, #123).
- Required description keys are `name` and `waterdepth`; a missing deployment window is a warning (#114).
- Output files are named from `name:`, not the folder name (#115, #117).
- Stacking reads each instrument's sampling interval from its time stamps, not `sample_interval_seconds` (#117).
- Stage 3 reads the whole mooring's stage-2 files for pressure, whichever instruments are asked for (#118).
- Stage 2 raises `MooringError` on a `deployment_time` / `recovery_time` it cannot parse (was: treated as absent) (#114).
- `oceanarray report` exits 1 when the mooring report fails (was: ignored) (#118).
- In-memory datasets hold the values their files will hold (float32, time encoding), so a full run and a re-run agree (#118).
- Private helpers follow one naming table (#119).

### Deprecated

Each old name warns and is removed in 0.7.0; the list is `oceanarray._deprecated.RENAMED` and the migration page.

- `oceanarray.parameters` → `oceanarray.config.parameters` (#118).
- The processor classes (`MooringProcessor`, `Stage2Processor`, `Stage3Processor`, `MooringStacker`, `MooringGridder`) → `process` / `run` or the pure stages (#118).
- `oceanarray.process(name, stage, proc_dir=…)` → `oceanarray.process(yaml_path, …)` (#118).
- `process --stage stack|grid` → `oceanarray run` (#118).
- `inspect.vars` / `attrs` → `inspect.variables` / `attributes` (#118).
- `legacy.process_rodb.normalize_by_middle_percent` / `normalize_dataset_by_middle_percent` → `to_zscore` / `to_zscore_dataset` (#121).
- CLI flags: `--serial` → `--only`, `--dt` → `--dt-seconds`, `process --report` → `--summary`, `plot --downsample` → `--downsample-seconds`, `export --overwrite` → `--force`, `stamp --stage` → `--declare`, `report -i/-s/-g/-A` → the long forms (#118, #123).
- `config.validation.validate_mooring_yaml` → `oceanarray.mooring.check` (#114).
- `plotters.timeseries.draw_grid` → xarray's `.plot.pcolormesh` (#121).
- Stage files without a `processing_stage` marker are read with a warning; mark them with `oceanarray stamp` (#117).
- `directory:` in a mooring description → `raw_dir` / `--raw-dir` (#114).

### Breaking changes

- Stack and grid files change: the hourly default, nearest sample and whole-step axis (#133), and a clamp ADCP given only `hab_bottom` / `hab_top` now stacked (#131).
- A QC override block with an unknown field, a malformed value, or a new variable without a `fail_span` is refused by `load` and an ERROR in `validate` (#123).
- An instrument whose `orientation` lacks its hab key (`hab_top` up, `hab_bottom` down) is refused by `load` and an ERROR in `validate` (#131).
- `oceanarray.processors` is now `oceanarray.pipeline`, with no shim (#115).
- `oceanarray.tools`, `oceanarray.utilities` and `pipeline.helpers` are gone; old → new on the migration page (#115, #120, #121).
- Figure-returning plot functions are `draw_<what>`, with no alias (#118).
- `writers.write` refuses to replace a file unless `overwrite=True`, and returns the path (#115).
- `TimeGriddingProcessor` and its filters are removed (#118).
- Removed as 0.5 announced: `canonicalise_units`, `format_units`, `UNIT_ALIASES`, `VARIABLE_UNIT_ALIASES` (#118).
- `oceanarray run` exits 0 when it finishes with instruments left out; `--strict` exits 1 (#118).
- The grid report's Overflow section is off unless `report_sections` asks for it (#130).
- `current_direction` uses `standard_name = "sea_water_velocity_to_direction"` (#123).

### Fixed

- A Nortek header with an unreadable coordinate system is `"UNK"` and stage 3 refuses to rotate it (was silently ENU) (#116).
- Timeless records (`NaT`) no longer crash stage 2; a RODB fill in `HH` is no longer read as midnight (#128, #131).
- Moorings with no position survive stage 3, the stack and the report (declination `"UNK"`) (#131).
- Report plots leave out only flags 3, 4 and 9, so interpolated pressure (8) is drawn (#118).
- Positions never read `60.00′`; a `nan` position reads `—` (#132).
- The report rebuilds a stale stack, grid or instrument page even when the summary is fresh (#118).
- Report text keeps its size on phones (#118).
- `bool` attributes are written as `int8` (#117).

## [0.5.1] — 2026-10-23

### Changed

- Report layer vendored from ctdcast into `reports/_vendored/`; NetCDF tables, history tables and the array map come from it (#106, #111).
- Units come from the shared tables (`config.unit_tables`); plot labels from `unit_label` (#107).
- ADCP bin pressures are tilt-corrected, except where the firmware already placed the bins (#112).
- `°` is accepted as `degree` (#110); N² keeps the spelling it arrives with (direct commit).
- Legacy vocabulary files moved under `legacy/` and are no longer shipped (#107).
- The CLI reference page is generated from the parser (#105).

### Added

- Readers for originator files: `file_type: oceansites` and `rodb`, and the `currentmeter` instrument (#108).
- `units_override` per instrument (#108).
- `stack: false` per instrument keeps it out of the stack and grid (#108).
- Unit spellings `decibar`, `meter/second`, `meter`, `psu`, `cm s-1` (#108).

### Deprecated

- `canonicalise_units`, `format_units`, `UNIT_ALIASES`, `VARIABLE_UNIT_ALIASES` (removed in 0.6.0) (#107).

## [0.5.0] — 2026-10-12

### Added

- `validate` refuses duplicate, blank and reserved serials (#101).

### Changed

- One NetCDF inventory appendix on the instrument, stack and grid reports (#103).
- Masthead nav from the shared macro (#100).
- One netCDF writer, `oceanarray.writers.write`; stage files shrink 58–66% (#98).
- Stage logs are written as UTF-8 (#98).
- cftime time coordinates keep their units and calendar (#99).
- Python 3.13 supported (#99).

### Breaking changes

- One units spelling per quantity in every file; an unknown or missing `units` stops that instrument (#102).
- `oceanarray process` runs stage 3 by default (#102).
- Oxygen saturation and AOU recomputed on a per-mass basis (were ~2.5% low) (#102).
- Python 3.11 or newer (#99).
- `tools.writers.save_dataset` and `save_OS_instrument` removed (#99).
- `None` attributes are dropped, not written as `""` (#99).
- Time is written as `seconds since 1970-01-01`; raw stored values change (#99).

## [0.4.0] — 2026-09-08

### Added

- caldip stub: the contract and a null `caldip_dir` hook in stage 3 (#92).
- `report --pdf` and `--pdf-dir` (#69, #90).
- Manifest-driven report pages (#78, #79, #80).
- `run` takes `-o`, `--report-dir`, `--sig-level` (#88).
- Zenodo DOI (#68); a hosted dune2 example report (#82).

### Changed

- Report subsystem refactor: vendored tokens and CSS, golden pages, `report/` → `reports/` (#70–#77, #83, #84).
- Packaging in `pyproject.toml`, CI matrix, ruff gate (#81, #85, #86).

### Fixed

- Cross-page links resolve in the merged PDF (#89).
- QC-flag resampling (#87).
- `--help` no longer crashes on Python 3.11 (#88).

### Breaking changes

- `oceanarray stack` / `grid` and `oceanarray logsheet` removed (#88).
- Python 3.10 or newer (#85).

## [0.3.0] — 2026-08-11

### Breaking changes

- `oceanarray.logsheet` removed; use the standalone `logsheet` package (#66).
- `oceanarray run` skips the grid when the stack fails (#65).

### Fixed

- Grid N² uses the mooring's latitude (was 0°) (#67).

### Changed

- One `STAGES` registry drives the CLI (#65); plot and report hardening, `VARIABLES` registry (#64); golden stage-1 tests (#63).

## [0.2.0] — 2026-08-07

### Breaking changes

- `oceanarray logsheet` disabled; `--basedir` removed (use `--raw-dir`, `--proc-dir`) (#52).
- `plotter.py` retired; import from `oceanarray.plotters.*` (#53).
- Processing modules moved to `oceanarray.processors.*` (#49, #59).

### Added

- `process --stage stack grid`, and `oceanarray.process()` (#58).
- Array report (#48); rotary spectra and wave diagnostics for ADCPs (#47).
- Release automation on `v*` tags (#61).

### Fixed

- QC flags follow the OceanSITES table (#54); irregular time axes in report figures (#50); placeholder turbidity units (#61).

### Deprecated

- `oceanarray stack` / `grid` (removed in 0.4.0) (#62); `rbr-hex-oa` and `sbe-asc` remapped (#60).

## [0.1.0] — 2026-07-27

First public release: stages 1–3 (Sea-Bird, Nortek, RBR, RDI), stack and grid, HTML reports (mooring, instrument, stack, grid, array), and the `process`, `run`, `validate`, `list` and `logsheet` commands.
