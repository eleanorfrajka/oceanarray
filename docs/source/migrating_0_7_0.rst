.. _migrating-0-7-0:

=============================
Upgrading from 0.6.2 to 0.7.0
=============================

Removed in 0.7.0
----------------

What 0.6.0 and 0.6.1 deprecated is gone; each now fails as any unknown name,
keyword or flag does.

- The old names of :doc:`migrating_0_6_0`: ``oceanarray.parameters`` (use
  ``oceanarray.config.parameters``), ``oceanarray.config.validation.validate_mooring_yaml``
  (``oceanarray.mooring.check``), ``oceanarray.inspect.vars`` / ``attrs``
  (``variables`` / ``attributes``), ``oceanarray.plotters.timeseries.draw_grid``
  (xarray's ``plot.pcolormesh``), and ``oceanarray.legacy.process_rodb.normalize_by_middle_percent``
  / ``normalize_dataset_by_middle_percent`` (``to_zscore`` / ``to_zscore_dataset``).
- The stage classes ``MooringProcessor``, ``Stage2Processor``, ``Stage3Processor``,
  ``MooringStacker`` and ``MooringGridder``: use ``oceanarray.process`` (stages 1–3)
  and ``oceanarray.run`` (the stack and grid), or the functions ``stage1``,
  ``stage2``, ``stage3``, ``stack`` and ``grid`` on datasets.
- ``process(name, stage, proc_dir=…)``, with ``oceanarray.pipeline.Stage``,
  ``STAGES`` and ``resolve_stage``: use ``process(mooring_path, paths)``.
- ``oceanarray process --stage stack|grid`` and the stack/grid flags of ``process``
  (``--dt-seconds``, ``--dp``, ``--pmin``, ``--pmax``): use ``oceanarray run``.
- The old flag spellings: ``--serial`` (``--only``), ``--dt`` (``--dt-seconds``),
  ``report -i/-s/-g/-A`` (``--instruments``, ``--stack``, ``--grid``, ``--all``),
  ``process --report`` (``--summary``), ``stamp --stage`` (``--declare``), ``export
  --overwrite`` (``--force``), ``plot --downsample`` (``--downsample-seconds``),
  ``plot --var_y`` / ``--var_color`` (``--var-y`` / ``--var-color``), ``concat
  --slope-angle`` (``--rotate-to``). argparse still takes an unambiguous prefix of
  a long flag, so ``--dt`` and ``--downsample`` now reach the new flags quietly.
- ``log_fn=`` on the transforms, and ``oceanarray.logger.enable_logging`` /
  ``disable_logging``: configure the ``oceanarray`` logger.
- ``grid(slope_angle=)`` and ``grid_site(slope_angle=)``: the Grid cat page takes
  ``rotate_to=``.
- A mooring YAML's ``directory:`` key: ``validate`` reports it as an ERROR; pass
  the raw-data root as ``raw_dir`` (``--raw-dir``).
- Stage files without a ``processing_stage`` marker are refused (``StageError``);
  mark them once with ``oceanarray stamp FILE... --declare N``.
- Files written before 0.6.1 hold the identity scalars as ``InstrDepth`` and
  ``serial_number``; they are no longer read as ``instrument_depth`` and
  ``instrument_serial``. Reprocess them (``oceanarray run --force``), or rename the
  two variables.
- ``oceanarray.config.parameters.QC_BAD_FLAGS``, removed without a deprecation:
  figures hide values by the ``mask_flags`` setting, through
  ``oceanarray.pipeline.masking.masked``.

Stage files carry ``clock_offset`` only when applied
----------------------------------------------------

Stage 1 no longer writes a ``clock_offset`` of 0 (it applies no clock correction),
and stage 2 writes the ``clock_offset`` variable only when it applies a non-zero
offset. A file with no offset therefore has no ``clock_offset`` variable: read it
with ``ds.get("clock_offset", 0)`` (an absent variable means no offset), not
``ds["clock_offset"]``. Rerun stage 2 to update existing files.

The clock tools moved to ``analysis``
-------------------------------------

``oceanarray.pipeline.clock`` (``offsets``, ``deployment``) is now
``oceanarray.analysis.clock``, unchanged. The old path still imports, with a
``DeprecationWarning``, until 0.8.0; change ``from oceanarray.pipeline.clock import …``
to ``from oceanarray.analysis.clock import …``.

Depth and pressure conversion moved out of ``pipeline.pressure``
-----------------------------------------------------------------

``pressure_from_depth`` and ``depth_from_pressure`` are now in ``oceanarray.physics``,
and ``ORIGINATOR_BIN_PRESSURE_ATTRS`` and ``originator_bin_geometry`` in
``oceanarray.readers.adcp_geometry``, unchanged. Importing them from
``oceanarray.pipeline.pressure`` still works, with a ``DeprecationWarning``, until
0.8.0; change ``from oceanarray.pipeline.pressure import pressure_from_depth`` to
``from oceanarray.physics import pressure_from_depth``.

The mooring YAML modules moved into ``oceanarray.mooring``
----------------------------------------------------------

Everything about the mooring YAML is now in the ``oceanarray.mooring`` package,
unchanged. ``from oceanarray import mooring`` and ``oceanarray.mooring.load``,
``check``, ``template``, ``save`` and the other names work as before.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old path
     - New path
   * - ``oceanarray.instruments``
     - ``oceanarray.mooring.instruments``
   * - ``oceanarray.location``
     - ``oceanarray.mooring.location``
   * - ``oceanarray.config.validation``
     - ``oceanarray.mooring.validation``
   * - ``oceanarray.catalog``
     - ``oceanarray.mooring.catalog``

The first three old paths still import, with a ``DeprecationWarning`` naming the
new one, until 0.8.0; change ``from oceanarray.instruments import instrument_entries``
to ``from oceanarray.mooring.instruments import instrument_entries``.
``oceanarray.catalog`` moved without an old path: import it as
``from oceanarray.mooring import catalog``, where ``key_for``, ``digest`` and
``sources_text`` are now ``catalog_key``, ``catalog_sha256`` and
``sensor_model_source``.

The mask-flag helpers moved to ``oceanarray.mask_flags``
--------------------------------------------------------

The old ``oceanarray.pipeline.masking`` names still import, with a
``DeprecationWarning`` naming the new one, until 0.8.0. ``rule_words`` →
``mask_flags_text`` gains a keyword-only ``table=`` (default ``False``, the old
text); the renamed functions otherwise keep the 0.6.2 call.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - New name
   * - ``oceanarray.pipeline.masking.resolve_mask_flags``
     - ``oceanarray.mask_flags.resolve_mask_flags``
   * - ``oceanarray.pipeline.masking.stack_rule``
     - ``oceanarray.mask_flags.resolve_stack_mask_flags``
   * - ``oceanarray.pipeline.masking.combine``
     - ``oceanarray.mask_flags.resolve_grid_mask_flags``
   * - ``oceanarray.pipeline.masking.union``
     - ``oceanarray.mask_flags.add_mask_flags``
   * - ``oceanarray.pipeline.masking.rule_words``
     - ``oceanarray.mask_flags.mask_flags_text``
   * - ``oceanarray.pipeline.masking.to_json``
     - ``oceanarray.mask_flags.to_json``
   * - ``oceanarray.pipeline.masking.Rule``
     - ``oceanarray.mask_flags.MaskFlags``
   * - ``oceanarray.pipeline.masking.STACK_ATTR``
     - ``oceanarray.mask_flags.STACK_ATTR``
   * - ``oceanarray.pipeline.masking.FLAGGED_VARIABLES``
     - ``oceanarray.mask_flags.FLAGGED_VARIABLES``
   * - ``oceanarray.pipeline.masking.FLAG_SOURCES``
     - ``oceanarray.mask_flags.FLAG_SOURCES``

Names moved without an old path
-------------------------------

These names moved, some under a new name, and no longer import from their old
module; change the import, e.g. ``from oceanarray.pipeline.attribution import check_people_block`` to
``from oceanarray.mooring.blocks import check_people_block``.

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Old path
     - New path
   * - ``oceanarray.pipeline.attribution``: ``check_people_block``,
       ``check_source_block``, ``PEOPLE_BLOCK_KEYS``, ``SOURCE_BLOCK_KEYS``
     - ``oceanarray.mooring.blocks``
   * - ``oceanarray.pipeline.qc.originator``: ``vocabulary``, ``OURS_ONLY``
     - ``oceanarray.originator_flags``: ``flag_meaning_table``, ``OURS_ONLY``
   * - ``oceanarray.provenance.changed_attr``
     - ``oceanarray.writers.dtypes.changed_attr``

Labels take the unit from the data
----------------------------------

``vlabel(var)`` and ``vunit(var)`` read the unit from the registry only, and
``var_unit_label(da)`` from the data only. They still work, with a
``DeprecationWarning``, until 0.8.0. Their replacements are in
``oceanarray.config.labels``. Change ``vlabel("temperature")`` to
``label_text(ds, "temperature")``, which takes the unit from the ``units`` attribute
of the data drawn (the registry's when the data carry none). Text drawn without data,
such as a fixed caption, uses ``registry_label(var)`` or ``registry_unit(var)``.

A label without a unit, or with the bare dimensionless ``1``, is the name alone.
Practical salinity and turbidity in ``1`` read ``PSU`` and ``NTU``; turbidity in
another unit, such as ``FTU``, keeps that unit. ``sigma0`` is now in the registry.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.config.parameters.vlabel``
     - ``oceanarray.config.labels.registry_label``; ``label_text`` with data
   * - ``oceanarray.config.parameters.vunit``
     - ``oceanarray.config.labels.registry_unit``; ``variable_unit_text`` with
       data
   * - ``oceanarray.config.unit_tables.var_unit_label``
     - ``oceanarray.config.labels.variable_unit_text``

Figure helpers ``masked`` and ``ruled``
---------------------------------------

The two figure helpers still work, with a ``DeprecationWarning``, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.plotters.helpers.masked``
     - ``oceanarray.pipeline.masking.masked``
   * - ``oceanarray.plotters.helpers.ruled``
     - ``oceanarray.mask_flags.STACK_ATTR in ds.attrs``

``masked(ds, var)`` now gives what ``oceanarray.pipeline.masking.masked`` gives,
as the figures do: a file that records no ``mask_flags`` rule (an instrument file,
a grid) hides values by the default rule (flag 4) in ``<var>_qc`` and in the
originator's mapped flag, no longer by flags 3, 4 and 9 in ``<var>_qc``. A stack
or Stack cat with a recorded rule gives the same values as before.

T-S contour helpers and colorbars
---------------------------------

These names still work, with a ``DeprecationWarning``, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.plotters.ts.sigma0_contours``
     - ``oceanarray.plotters.ts_panels.draw_ts_contours``
   * - ``oceanarray.plotters.ts.draw_sigma0_contours``
     - ``oceanarray.plotters.ts_panels.draw_ts_contours``
   * - ``oceanarray.plotters.ts.SIGMA_LABEL_EDGE``
     - ``oceanarray.plotters.ts_panels.SIGMA_LABEL_EDGE``
   * - ``oceanarray.plotters.ts.SIGMA_LABELS_PER_CONTOUR``
     - ``oceanarray.plotters.ts_panels.SIGMA_LABELS_PER_CONTOUR``
   * - ``oceanarray.plotters.ts.SIGMA_LABEL_SPACING``
     - ``oceanarray.plotters.ts_panels.SIGMA_LABEL_SPACING``
   * - ``oceanarray.plotters.ts.sigma_contour_levels``
     - ``oceanarray.plotters.ts_panels.sigma_contour_levels``
   * - ``oceanarray.plotters.primitives.colorbar_norm``
     - ``oceanarray.plotters.colorbars.colorbar_norm``
   * - ``oceanarray.plotters.primitives.nice_colorbar_bounds``
     - ``oceanarray.plotters.colorbars.nice_colorbar_bounds``
   * - ``oceanarray.plotters.primitives.nice_colorbar_ticks``
     - ``oceanarray.plotters.ticks.nice_ticks``
   * - ``oceanarray.plotters.primitives.unit_colorbar``
     - ``oceanarray.plotters.colorbars.unit_colorbar``
   * - ``oceanarray.config.parameters.COLORBAR_PLOW``
     - ``oceanarray.plotters.colorbars.colorbar_norm(percentiles=...)``
   * - ``oceanarray.config.parameters.COLORBAR_PHIGH``
     - ``oceanarray.plotters.colorbars.colorbar_norm(percentiles=...)``

T-S figures
-----------

The T-S figure functions are named ``fig_<what>``. The old names still work, with
a ``DeprecationWarning``, until 0.8.0. One figure, ``fig_ts_diagram``, replaces
the instrument and stack two-panel figures: it takes a dataset (open an instrument
file with ``xarray.load_dataset``), and ``flag_sources=`` marks suspect and bad
values. ``fig_ts_heatmap`` returns the figure alone and puts the bounds that
``draw_grid_ts_diagram`` returned in ``record=``.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.plotters.ts.draw_ts_diagram``
     - ``oceanarray.plotters.ts.fig_ts_diagram``
   * - ``oceanarray.plotters.ts.draw_stack_ts_diagram``
     - ``oceanarray.plotters.ts.fig_ts_diagram``
   * - ``oceanarray.plotters.ts.draw_grid_ts_diagram``
     - ``oceanarray.plotters.ts.fig_ts_heatmap``
   * - ``oceanarray.plotters.ts.draw_ts_by_deployment``
     - ``oceanarray.plotters.ts.fig_ts_by_deployment``
   * - ``oceanarray.plotters.ts.draw_ts_points_by_deployment``
     - ``oceanarray.plotters.ts.fig_ts_by_deployment(show='points')``
   * - ``oceanarray.plotters.ts.draw_ts_medians``
     - ``oceanarray.plotters.ts.fig_ts_by_deployment(show='medians')``
   * - ``oceanarray.plotters.site.draw_site_ts``
     - ``oceanarray.plotters.ts.fig_ts_profiles``
   * - ``oceanarray.plotters.draw_ts_diagram``
     - ``oceanarray.plotters.fig_ts_diagram``
   * - ``oceanarray.plotters.draw_stack_ts_diagram``
     - ``oceanarray.plotters.fig_ts_diagram``
   * - ``oceanarray.plotters.draw_grid_ts_diagram``
     - ``oceanarray.plotters.fig_ts_heatmap``

``symmetric_limit`` moved to ``plotters.helpers``
-------------------------------------------------

``oceanarray.plotters.site.symmetric_limit`` (the shared ± colour limit of the
velocity sections) is now ``oceanarray.plotters.helpers.symmetric_limit``. The old
path still imports, with a ``DeprecationWarning``, until 0.8.0.

Keywords that say what they carry
---------------------------------

A keyword that takes the loaded mooring YAML (a dict) is now ``mooring_dict=``
(``mooring_dicts=`` for several), one that takes the path of a ``*.mooring.yaml``
file is ``mooring_path=`` (``mooring_paths=`` for several), one that takes either a
path or a dict is ``mooring=``, and one that takes the loaded array YAML is
``array_dict=``. A call that gives the argument by position is unchanged. The old
keyword still works, with a ``DeprecationWarning`` naming the new one, until
0.8.0; change ``resolve_spectrum_markers(description=d)`` to
``resolve_spectrum_markers(mooring_dict=d)`` or ``resolve_spectrum_markers(d)``.

.. list-table::
   :header-rows: 1
   :widths: 70 30

   * - Old keyword
     - New keyword
   * - ``oceanarray.mooring.resolve_report_sections(description=)``
     - ``mooring_dict=``
   * - ``oceanarray.mooring.resolve_spectrum_markers(description=)``
     - ``mooring_dict=``
   * - ``oceanarray.mooring.settings_yaml(cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.mooring.serial_collision_errors(mooring_config=)``
     - ``mooring=``
   * - ``oceanarray.mooring.location.parse_latlon(cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.mooring.location.parse_latlon_with_source(cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.pipeline.read_mooring.header_attrs(cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.pipeline.stack.mooring_attrs(mooring_config=)``
     - ``mooring_dict=``
   * - ``oceanarray.pipeline.concat.concat(descriptions=)``
     - ``mooring_dicts=``
   * - ``oceanarray.pipeline.concat.concat_moorings(descriptions=)``
     - ``mooring_paths=``
   * - ``oceanarray.pipeline.qc.load_qc_config(mooring_cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.reports.MooringReport.generate(cfg=)``
     - ``mooring_dict=``
   * - ``oceanarray.reports.MooringReport.generate(yaml_path=)``
     - ``mooring_path=``
   * - ``oceanarray.pipeline.oceansites.to_oceansites(array=)``
     - ``array_dict=``
   * - ``oceanarray.stage1(mooring=)``,
       ``oceanarray.stage2(mooring=)``,
       ``oceanarray.stage3(mooring=)``,
       ``oceanarray.stack(mooring=)``,
       ``oceanarray.pipeline.stack.stack_stale_reason(mooring=)``,
       ``oceanarray.pipeline.stack.people_source_sha256(mooring=)``,
       ``oceanarray.mask_flags.resolve_stack_mask_flags(mooring=)``,
       ``oceanarray.mooring.catalog.lookup(mooring=)``,
       ``oceanarray.mooring.catalog.catalog_sha256(mooring=)``,
       ``oceanarray.mooring.instruments.instrument_entries(mooring=)``,
       ``oceanarray.mooring.save(mooring=)``,
       ``oceanarray.pipeline.oceansites.to_oceansites(mooring=)``,
       ``oceanarray.pipeline.oceansites.deployment_code(mooring=)``,
       ``oceanarray.pipeline.oceansites.platform_code(mooring=)``,
       ``oceanarray.pipeline.raw_files.resolve_raw_file(mooring=)``,
       ``oceanarray.pipeline.read_mooring.join_raw(mooring=)``
     - ``mooring_dict=``

Mooring YAMLs in their own folder
---------------------------------

New in 0.7.0: a paths file, ``paths.yaml``, says where a project's folders are
(:ref:`paths-file`), and the mooring YAMLs live in its ``yaml_dir``, apart from the
processed files. ``oceanarray.Paths.mooring_path`` and ``mooring_paths`` still find a
mooring YAML in the processed-data folder, as in the standard structure until now,
with a ``DeprecationWarning``, until 0.8.0; move each YAML to its ``yaml_dir``.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old location
     - New location
   * - ``a mooring YAML inside proc_dir/<mooring_name>/``
     - ``<yaml_dir>/<mooring_name>.mooring.yaml``

The verbs take ``mooring_path`` and ``paths``
---------------------------------------------

``run``, ``process``, ``report`` and ``export`` take the mooring YAML's path and an
``oceanarray.Paths`` (:ref:`paths-file`), and nothing else about where files are;
``oceanarray.mooring.load`` and ``check`` take the YAML's path. Every folder comes
from ``paths``: the stage, stack and grid files from ``paths.mooring_dir(name)``,
the raw files from ``paths.raw_mooring_dir(name)``, the pages (and the PDF, beside
them) from ``paths.report_mooring_dir(name)``, the OceanSITES files from
``paths.export_dir``. A mooring whose folder is not ``<dir>/<mooring_name>`` gets it
from ``paths.with_mooring``. Change

.. code-block:: python

   oa.run("proc/M2_2016/M2_2016.mooring.yaml", raw_dir="raw")

to

.. code-block:: python

   paths = oa.Paths(raw_dir="raw", proc_dir="proc")
   oa.run("proc/M2_2016/M2_2016.mooring.yaml", paths)

The old forms still work, with one ``DeprecationWarning`` naming the new call, until
0.8.0, and write the same files to the same folders as before: a verb called without
``paths`` works in the folder holding the YAML (``mooring_dir=``, the mooring's own
folder, overrides it), its raw files in ``<raw_dir>/<that folder's name>``, its
pages in ``<folder>/report`` (the recovery table in the folder itself), its
OceanSITES files in ``<folder>/oceansites``. A mooring folder or a loaded mooring
YAML (a dict) given in place of the path, and the first argument given as
``mooring=``, warn the same way. The command line is unchanged.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Old form
     - Use instead
   * - ``a verb called without paths``
     - ``an oceanarray.Paths as the second argument, e.g. oceanarray.run(mooring_path, paths)``
   * - ``a mooring folder in place of a verb's mooring_path``
     - ``the folder's <mooring_name>.mooring.yaml as mooring_path``
   * - ``a mooring dict in place of a mooring_path``
     - ``the mooring YAML's path as mooring_path``
   * - ``oceanarray.process(mooring=)``, ``oceanarray.run(mooring=)``,
       ``oceanarray.export(mooring=)``, ``oceanarray.mooring.load(mooring=)``,
       ``oceanarray.mooring.check(mooring=)``, ``oceanarray.report(mooring=)``
     - ``mooring_path=``
   * - ``oceanarray.report(kind=)``
     - ``oceanarray.report_array(array_path, paths) for kind='array', oceanarray.recovery_table(mooring_path, paths) for kind='recovery', and no kind= for a mooring's pages``
   * - ``oceanarray.process(mooring_dir=)``
     - ``paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.process(mooring_path, paths)``
   * - ``oceanarray.process(raw_dir=)``
     - ``oceanarray.Paths(raw_dir=...) in oceanarray.process(mooring_path, paths)``
   * - ``oceanarray.process(caldip_dir=)``
     - ``oceanarray.Paths(caldip_dir=...) in oceanarray.process(mooring_path, paths)``
   * - ``oceanarray.run(mooring_dir=)``
     - ``paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.run(mooring_path, paths)``
   * - ``oceanarray.run(raw_dir=)``
     - ``oceanarray.Paths(raw_dir=...) in oceanarray.run(mooring_path, paths)``
   * - ``oceanarray.run(caldip_dir=)``
     - ``oceanarray.Paths(caldip_dir=...) in oceanarray.run(mooring_path, paths)``
   * - ``oceanarray.report(mooring_dir=)``
     - ``paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.report(mooring_path, paths)``
   * - ``oceanarray.report(proc_dir=)``
     - ``oceanarray.Paths(proc_dir=...) in oceanarray.report(mooring_path, paths) or oceanarray.report_array(array_path, paths)``
   * - ``oceanarray.report(raw_dir=)``
     - ``oceanarray.Paths(raw_dir=...) in oceanarray.report(mooring_path, paths)``
   * - ``oceanarray.report(out_dir=)``
     - ``paths.with_mooring(mooring_name, report_dir=...) in oceanarray.report(mooring_path, paths)``
   * - ``oceanarray.report(report_dir=)``
     - ``oceanarray.Paths(report_dir=...) in oceanarray.report(mooring_path, paths)``
   * - ``oceanarray.report(pdf_dir=)``
     - ``oceanarray.report(mooring_path, paths, pdf=True), which writes the PDF beside the pages``
   * - ``oceanarray.export(mooring_dir=)``
     - ``paths.with_mooring(mooring_name, proc_dir=...) in oceanarray.export(mooring_path, paths)``
   * - ``oceanarray.export(out_dir=)``
     - ``oceanarray.Paths(export_dir=...) in oceanarray.export(mooring_path, paths)``
   * - ``oceanarray.export(array=)``
     - ``array_path= (a path); for a parsed mapping, oceanarray.pipeline.oceansites.to_oceansites(array_dict=)``
   * - ``oceanarray.mooring.load(proc_dir=)``
     - ``oceanarray.mooring.load(paths.mooring_path(mooring_name))``

The ``paths`` functions take ``mooring_name``
---------------------------------------------

A mooring's folders come from an ``oceanarray.Paths``; the module functions that
built them still work, with a ``DeprecationWarning``, until 0.8.0. The file-name
functions keep their first argument (the folder, or for ``stage_output_name`` the
mooring's name) and take the rest by keyword, the name as ``mooring_name=``;
change ``stage_file(folder, name, "microcat", serial, 3)`` to
``stage_path(folder, mooring_name=name, instrument="microcat", serial=serial, stage=3)``.
The old order and the old keyword still work, with one ``DeprecationWarning``,
until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Old form
     - Use instead
   * - ``oceanarray.paths.mooring_proc_dir``
     - ``oceanarray.Paths(proc_dir=...).mooring_dir(mooring_name)``
   * - ``oceanarray.paths.raw_mooring_dir``
     - ``oceanarray.Paths(raw_dir=...).raw_mooring_dir(mooring_name)``
   * - ``oceanarray.paths.resolve_report_dir``
     - ``oceanarray.Paths(report_dir=...).report_mooring_dir(mooring_name)``
       (``report_dir/<mooring_name>``), or
       ``paths.with_mooring(mooring_name, report_dir=folder)`` for an exact folder
       such as ``<mooring_dir>/report``
   * - ``oceanarray.paths.resolve_pdf_path``
     - ``paths.report_mooring_dir(mooring_name), where oceanarray.report(mooring_path, paths, pdf=True) writes <mooring_name>_report.pdf``
   * - ``oceanarray.paths.stage_file(positional arguments)``
     - ``keyword arguments: mooring_name=, instrument=, serial=, stage=``
   * - ``oceanarray.paths.product_file(positional arguments)``
     - ``keyword arguments: mooring_name=, product=``
   * - ``oceanarray.paths.stage_output_name(positional arguments)``
     - ``keyword arguments: serial=, stage=, tag=``
   * - ``oceanarray.paths.stage_file(name=)``,
       ``oceanarray.paths.product_file(name=)``,
       ``oceanarray.paths.stage_output_name(mooring=)``,
       ``oceanarray.paths.require_current_layout(mooring=)``
     - ``mooring_name=``
   * - ``oceanarray.paths.require_current_layout(proc_root=)``
     - ``proc_dir=``

One base for the package's errors
---------------------------------

Every error oceanarray raises now derives from ``OceanarrayError``
(``MooringError``, ``ReaderError``, ``StageError``, ``UnitsError``, ``OceanSitesError``,
``CaldipError``, ``LegacyLayoutError``); each keeps its built-in base, so ``except ValueError``
still works. A file a reader cannot read raises ``ReaderError``, and a problem in the
mooring YAML found while processing raises ``MooringError``; both were a plain
``ValueError``. ``StageError`` is no longer a ``MooringError``: code that caught a
wrong-stage file with ``except MooringError`` should catch ``StageError`` or
``OceanarrayError``. ``StageError`` and ``ValidationIssue`` are defined in
``oceanarray.exceptions``; import them from there (or ``StageError`` from
``oceanarray``).

Data warnings are log records
-----------------------------

Problems found while reading or reporting (records dropped for a missing time,
unexpected units, a stage file without its marker, an attribute dropped on writing)
were Python ``UserWarning`` s; they are now ``WARNING`` records of the ``oceanarray``
logger, so they also reach the stage log files. Code that caught them with
``warnings.catch_warnings`` or ``pytest.warns`` should read the log instead
(``caplog`` in pytest). Deprecations are still ``DeprecationWarning`` s.

A missing folder or mooring YAML raises
---------------------------------------

``MooringReport.generate`` and ``generate_recovery_table`` returned ``None`` when the
processing folder or the mooring YAML was missing, printing the reason. They now raise
``MooringError`` with the path in the message. Replace a check for ``None`` with
``except MooringError``. The ``oceanarray`` commands already stopped
with an error; only the message changes.

No pitch or roll flags
----------------------

Tilt QC is on the geometric tilt only (``QC_TILT``, overridden by ``tilt_qc``), so
``qc_ranges: pitch`` / ``roll`` are no longer applied and stage 3 writes no
``pitch_qc`` / ``roll_qc``; the stack no longer carries them. A mooring YAML that
still sets them gets a warning; remove them, and set ``tilt_qc`` to change the
thresholds.

Grid levels are ``pmin_dbar`` and ``pmax_dbar``
-----------------------------------------------

A grid file now records its pressure range as ``pmin_dbar`` and ``pmax_dbar`` (with
``dp_dbar``, unchanged), the same words as ``pmin``/``pmax`` in the YAML, the call and
the CLI. Grids written before carry ``p_start_dbar`` / ``p_end_dbar``; oceanarray still
reads them (pages, the check whether a grid is current), but code of your own that reads
these attributes should read the new names, falling back to the old ones for older
files. The default levels (200 to 1000 dbar every 20 dbar) moved from
``oceanarray.pipeline._run.DEFAULTS``, which is gone, to
``oceanarray.config.parameters``: ``GRID_PMIN_DBAR``, ``GRID_PMAX_DBAR`` and
``GRID_DP_DBAR`` (and ``STACK_DT_SECONDS`` for the stack's time step).

An instrument's depth: one resolver, the hab first
--------------------------------------------------

An instrument's nominal depth, its typical depth as deployed, is ``waterdepth - hab``
(the hab is set by how the mooring is built, ``waterdepth`` comes from the
bathymetry); an entry without a hab uses its ``nominal_depth`` (m, positive down).
One function gives it everywhere: the stage files, the stack and the report pages
(the mooring report's table read ``depth:`` first, so it could show another depth
than the data). When both are given the hab wins, where ``nominal_depth`` used to.

An instrument's ``depth:``, as moordiag's ``enrich`` writes it
(``-(waterdepth - hab)``), is never read. ``oceanarray validate`` and
``mooring.check`` warn when it no longer matches the hab and ``waterdepth`` (it is
stale: rerun ``enrich``, or remove the line), or when the entry has no hab; a
``nominal_depth`` that differs from ``waterdepth - hab`` is a warning too. A negative
``nominal_depth`` is an error.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Old name
     - Use instead
   * - ``oceanarray.instruments.nominal_depth``
     - ``oceanarray.mooring.instruments.resolve_nominal_depth``, which puts the hab
       first; the old name keeps 0.6.2's order (``nominal_depth`` first) until 0.8.0

ADCP seabed and surface flags
-----------------------------

``seabed_qc`` and ``surface_qc`` follow one rule: 4 beyond the boundary, 4 in the
water within ``D·(1 − cos θ) + cell size`` of it when the ADCP looks toward it (the
side-lobe zone; ``D`` is the transducer-to-boundary distance, ``θ`` the beam angle),
otherwise 1. There is no flag 3 and no fixed 20 m margin: below-seabed bins that were
3 are 4, and the bins in the side-lobe zone, which were 1 or 3, are 4. The beam angle
comes from the file (``beam_angle_deg``) or an optional ``beam_angle_deg:`` on the
instrument entry, and is never assumed: an ADCP with neither (e.g. an imported
OceanSITES file) gets no side-lobe zone, only the bins beyond the boundary are 4, and
the flag says so; add ``beam_angle_deg:`` to its entry and rerun from stage 1. The
cell size falls back to the bin spacing, with a warning. Rerun stage 3 to update
existing files. The margin keywords still work, with a ``DeprecationWarning``, until 0.8.0,
and are ignored.

.. list-table::
   :header-rows: 1
   :widths: 45 55

   * - Old keyword
     - Use instead
   * - ``oceanarray.pipeline.qc.adcp.apply_adcp_seabed_qc(fail_margin_m=)``
     - ``nothing: the side-lobe zone follows from the beam angle and cell size, and the keyword is ignored``
   * - ``oceanarray.pipeline.qc.adcp.apply_adcp_surface_qc(suspect_margin_m=)``
     - ``nothing: the side-lobe zone follows from the beam angle and cell size, and the keyword is ignored``

Internal names are private
--------------------------

Names that only oceanarray itself uses now start with ``_``, and
``oceanarray.pipeline.attribution`` is the private ``pipeline._attribution``. The
old names still import, with a ``DeprecationWarning``, until 0.8.0. They have no
public replacement: they are internal helpers. ``oceanarray.cli`` keeps only
``main`` and ``build_parser``; run a subcommand as the command it is
(``oceanarray report …``).

.. list-table::
   :header-rows: 1
   :widths: 60 40

   * - Old name
     - Use instead
   * - ``oceanarray.pipeline.sensors.is_record``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.sensors.link_derived``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.sensors.record_name``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.sensors.record_of``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.sensors.sensor_record``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.qc.originator.translate``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.qc.originator.add_mapped``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.qc.originator.entries_text``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.concat.chunks``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.concat.is_site_stack``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.read_mooring.join_raw``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.summary.RunSummary``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.plotters.flags.adcp_groups``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.plotters.flags.flagged_rows``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.analysis.site.bin_means``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.analysis.derived.InstrumentLevel``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.analysis.derived.KnockdownRecord``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.analysis.site.DisplayBins``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.plotters.primitives.SectionScale``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.plotters.ts.SigmaContours``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.readers.nortek.to_canonical_nortek``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.clock.deployment.compute_threshold_sigma_band``
     - ``nothing public: an internal helper of oceanarray``
   * - ``oceanarray.pipeline.attribution``
     - ``nothing public: its helpers are internal to oceanarray (bare_doi is oceanarray.mooring.blocks.bare_doi)``
   * - ``oceanarray.config.validation.validate_mooring``
     - ``oceanarray.mooring.check``
   * - ``oceanarray.config.validation.check_serials``
     - ``oceanarray.mooring.check``
   * - ``oceanarray.logger.with_stage_handlers``
     - ``oceanarray.logger.StageLog``
   * - ``oceanarray.cli.cmd_animate``
     - ``the oceanarray animate command``
   * - ``oceanarray.cli.cmd_concat``
     - ``the oceanarray concat command``
   * - ``oceanarray.cli.cmd_export``
     - ``the oceanarray export command``
   * - ``oceanarray.cli.cmd_init``
     - ``the oceanarray init command``
   * - ``oceanarray.cli.cmd_list``
     - ``the oceanarray list command``
   * - ``oceanarray.cli.cmd_plot``
     - ``the oceanarray plot command``
   * - ``oceanarray.cli.cmd_process``
     - ``the oceanarray process command``
   * - ``oceanarray.cli.cmd_report``
     - ``the oceanarray report command``
   * - ``oceanarray.cli.cmd_run``
     - ``the oceanarray run command``
   * - ``oceanarray.cli.cmd_stamp``
     - ``the oceanarray stamp command``
   * - ``oceanarray.cli.cmd_validate``
     - ``the oceanarray validate command``

``force=`` for every verb
-------------------------

``export``, ``concat_moorings`` and ``grid_site`` take ``force=`` to replace files
that exist, as ``process``, ``run`` and ``report`` do; ``overwrite=`` stays on the
writers (``write``, ``write_mooring``, ``mooring.save``). The old keyword still
works, with a ``DeprecationWarning``, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 70 30

   * - Old keyword
     - New keyword
   * - ``oceanarray.export(overwrite=)``
     - ``force=``
   * - ``oceanarray.pipeline.concat.concat_moorings(overwrite=)``
     - ``force=``
   * - ``oceanarray.pipeline.grid.grid_site(overwrite=)``
     - ``force=``

``latitude=`` and ``longitude=``
--------------------------------

These functions name a position ``latitude`` and ``longitude``, as ``gsw`` does. A
call that gives them by position is unchanged; ``lat=`` and ``lon=`` still work,
with a ``DeprecationWarning``, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 70 30

   * - Old keyword
     - New keyword
   * - ``oceanarray.pipeline.coordinate.apply_beam_to_enu(lat=)``
     - ``latitude=``
   * - ``oceanarray.pipeline.coordinate.apply_beam_to_enu(lon=)``
     - ``longitude=``
   * - ``oceanarray.pipeline.coordinate.apply_declination_to_enu(lat=)``
     - ``latitude=``
   * - ``oceanarray.pipeline.coordinate.apply_declination_to_enu(lon=)``
     - ``longitude=``
   * - ``oceanarray.pipeline.pressure.compute_adcp_bin_pressure(lat=)``
     - ``latitude=``
   * - ``oceanarray.pipeline.qc.adcp.apply_adcp_seabed_qc(lat=)``
     - ``latitude=``
   * - ``oceanarray.pipeline.qc.adcp.apply_adcp_surface_qc(lat=)``
     - ``latitude=``
   * - ``oceanarray.plotters.spectrum.spectrum_markers(lat=)``
     - ``latitude=``
   * - ``oceanarray.plotters.timeseries.draw_grid_n2(lat=)``
     - ``latitude=``
   * - ``oceanarray.plotters.spectrum.draw_spectrum(lat=)``
     - ``latitude=``
   * - ``oceanarray.plotters.spectrum.draw_grid_rotary_spectrum(lat=)``
     - ``latitude=``

Keywords that say what they hold
--------------------------------

One dataset is ``ds``, an array ``values``, several of a thing a plural, a file
written ``out_path`` and its folder ``out_dir``; words are not abbreviated. A call
that gives the argument by position is unchanged; the old keyword still works, with
a ``DeprecationWarning``, until 0.8.0. The report's page switches are one
argument naming the pages: ``oa.report(..., pages=["stack", "grid"])`` and
``oceanarray report MOORING --pages stack grid``. ``instruments=``, ``stack=``,
``grid=`` and ``report --instruments``, ``--stack``, ``--grid`` still work, with a
warning, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 70 30

   * - Old keyword
     - New keyword
   * - ``oceanarray.report(instruments=)``
     - ``pages=["instruments"]``
   * - ``oceanarray.report(stack=)``
     - ``pages=["stack"]``
   * - ``oceanarray.report(grid=)``
     - ``pages=["grid"]``
   * - ``oceanarray.report(sig_level=)``
     - ``sigma_levels=``
   * - ``oceanarray.reports.MooringReport.generate(outdir=)``
     - ``out_dir=``
   * - ``oceanarray.inspect.variables(data=)``
     - ``ds=``
   * - ``oceanarray.inspect.attributes(data=)``
     - ``ds=``
   * - ``oceanarray.pipeline.clock.offsets.split_value(data=)``
     - ``values=``
   * - ``oceanarray.analysis.spectral.select_levels(data=)``
     - ``values=``
   * - ``oceanarray.pipeline.gridders.filters.filter_sigma_tukey(data=)``
     - ``values=``
   * - ``oceanarray.plotters.primitives.pcolormesh_panel(data=)``
     - ``values=``
   * - ``oceanarray.plotters.current.draw_rose_grid(serial_list=)``
     - ``serials=``
   * - ``oceanarray.plotters.diagnostic.draw_windows(instr_type=)``
     - ``instrument_type=``
   * - ``oceanarray.plotters.current.progressive_vector(dt_s=)``
     - ``dt_seconds=``
   * - ``oceanarray.readers.sbe.repair_sbe_ascii(file_path=)``
     - ``path=``
   * - ``oceanarray.pipeline.raw_files.find_file_tag(filename=)``
     - ``path=``
   * - ``oceanarray.pipeline.clock.offsets.load_mooring_instruments(output_path=)``
     - ``proc_dir=``
   * - ``oceanarray.pipeline.gridders.rapid_interp.save_climatology(output_path=)``
     - ``out_path=``
   * - ``oceanarray.plotters.animation.animate_hodograph(output_path=)``
     - ``out_path=``
   * - ``oceanarray.reports.combine_mooring_pdf(output_path=)``
     - ``out_path=``
   * - ``oceanarray.plotters.draw_microcat_raw(save_path=)``
     - ``out_path=``
   * - ``oceanarray.plotters.draw_aquadopp_raw(save_path=)``
     - ``out_path=``
   * - ``oceanarray.plotters.draw_mooring_timeseries(save_path=)``
     - ``out_path=``
   * - ``oceanarray.pipeline.concat.shown_depths(bins=)``
     - ``which_bins=``

Functions named for what they return
------------------------------------

These names still work, with a ``DeprecationWarning``, until 0.8.0. The old
``hab_for``, ``format_latlon`` and ``format_ddm`` keep their 0.6.2 arguments and
output; the new ``resolve_hab`` returns meters (None for a hab that is not a
number), and one ``latitude_text`` / ``longitude_text`` takes ``format=``
(``"ddm"`` or ``"decimal"``) and ``decimals=`` where ``format_latlon`` took ``ndp=``.
A function that returns a file's path ends ``_path``; ``stage_file`` and
``product_file`` also keep their 0.6.2 calls.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.instruments.hab_for``
     - ``oceanarray.mooring.instruments.resolve_hab``
   * - ``oceanarray.location.format_latlon``
     - ``oceanarray.mooring.location.latitude_text`` and ``longitude_text``
       (``format='decimal'``)
   * - ``oceanarray.location.format_ddm``
     - ``oceanarray.mooring.location.latitude_text`` or ``longitude_text``
   * - ``oceanarray.logger.format_rel_path``
     - ``oceanarray.logger.rel_path_text``
   * - ``oceanarray.logger.format_time``
     - ``oceanarray.logger.time_text``
   * - ``oceanarray.pipeline.qc.originator.dictionary``
     - ``oceanarray.originator_flags.flag_translation``
   * - ``oceanarray.readers.load_nortek_csv``
     - ``oceanarray.readers.read_nortek_csv`` (``path=`` for ``file_path=``)
   * - ``oceanarray.readers.nortek.load_nortek_csv``
     - ``oceanarray.readers.nortek.read_nortek_csv``
   * - ``oceanarray.paths.stage_file``
     - ``oceanarray.paths.stage_path``
   * - ``oceanarray.paths.product_file``
     - ``oceanarray.paths.product_path``
   * - ``oceanarray.paths.stale_file``
     - ``oceanarray.paths.stale_path``
   * - ``oceanarray.pipeline.calibration.caldip_file``,
       ``oceanarray.pipeline.calibration.dips.caldip_file``
     - ``oceanarray.pipeline.calibration.caldip_path``,
       ``oceanarray.pipeline.calibration.dips.caldip_path``

``draw_grid_sigma``
-------------------

No report page draws it. The two are not equivalent. ``draw_grid_sigma`` read
whatever ``sigma*`` fields a grid stored and drew a panel for each, so it could
show ``sigma1``/``sigma3``/``sigma4`` (referenced to 1000/3000/4000 dbar) as well
as a stored ``sigma0`` as the originator computed it. ``draw_grid_potential_density``
instead computes σ from temperature and salinity on the grid, at one reference per
call, and supports only ``reference="sigma0"`` and ``reference="sigma2"``; call it
once per reference. So the replacement does not carry over a stored σ field or the
σ1/σ3/σ4 references. oceanarray's own pipeline writes only σ0 and σ2, so no report
output changes; this matters only for an imported grid that stored the other
references. The helper could later be re-expanded to pass a stored σ field through
unchanged and to compute the remaining references. ``draw_grid_sigma`` still works,
with a ``DeprecationWarning``, until 0.8.0.

.. list-table::
   :header-rows: 1
   :widths: 50 50

   * - Old name
     - Use instead
   * - ``oceanarray.plotters.timeseries.draw_grid_sigma``
     - ``oceanarray.plotters.timeseries.draw_grid_potential_density`` with
       ``reference="sigma0"`` or ``reference="sigma2"``, one call per reference

``validate --fail-on-warnings``
-------------------------------

``oceanarray validate --strict`` is now ``--fail-on-warnings``: ``--strict`` means
"stop at the first failure" in ``process`` and ``run``. The old spelling still
works, with a warning, until 0.8.0.
