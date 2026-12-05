:mod:`oceanarray` API reference
================================

Load and process moored oceanographic time series data from raw instrument
format to array-integrated products.

Public API
----------

``import oceanarray as oa`` gives every name below (``oceanarray.__all__``); each
loads on first use. The verbs take a mooring as its ``*.mooring.yaml`` path and the
folders as an ``oceanarray.Paths`` (:ref:`paths-file`).

.. code-block:: python

   import oceanarray as oa

   paths = oa.Paths(raw_dir="raw/", proc_dir="proc/", report_dir="reports/")
   mooring_path = "proc/dune2_1_2026/dune2_1_2026.mooring.yaml"
   oa.run(mooring_path, paths, report=True)   # stages 1-3, stack, grid, report

   # or step by step, on datasets
   mooring_dict = oa.mooring.load(mooring_path)
   ds2 = oa.read_mooring(mooring_path, stage=2)
   ds3 = oa.stage3(ds2, mooring_dict)
   stacked = oa.stack(ds3, mooring_dict, dt_seconds=600)

The verbs
^^^^^^^^^

.. autofunction:: oceanarray.run
   :no-index:

.. autofunction:: oceanarray.process
   :no-index:

.. autofunction:: oceanarray.report
   :no-index:

.. autofunction:: oceanarray.report_array
   :no-index:

.. autofunction:: oceanarray.recovery_table
   :no-index:

.. autofunction:: oceanarray.export
   :no-index:

On datasets
^^^^^^^^^^^

.. autofunction:: oceanarray.read
   :no-index:

.. autofunction:: oceanarray.read_mooring
   :no-index:

.. autofunction:: oceanarray.stage1
   :no-index:

.. autofunction:: oceanarray.stage2
   :no-index:

.. autofunction:: oceanarray.stage3
   :no-index:

.. autofunction:: oceanarray.stack
   :no-index:

.. autofunction:: oceanarray.grid
   :no-index:

.. autofunction:: oceanarray.concat
   :no-index:

.. autofunction:: oceanarray.write
   :no-index:

.. autofunction:: oceanarray.write_mooring
   :no-index:

Where things are
^^^^^^^^^^^^^^^^

.. autoclass:: oceanarray.Paths
   :members:
   :no-index:

Errors
^^^^^^

.. autoexception:: oceanarray.OceanarrayError
   :no-index:

.. autoexception:: oceanarray.MooringError
   :no-index:

.. autoexception:: oceanarray.StageError
   :no-index:

.. autoexception:: oceanarray.ReaderError
   :no-index:

Pipeline internals
------------------

process
^^^^^^^
The ``pipeline`` package: ``process`` and ``run``, the ``STAGES`` registry and
``resolve_stage()`` used by the pre-0.6 call form.

.. automodule:: oceanarray.pipeline
   :members:
   :undoc-members:

mooring
^^^^^^^
``oceanarray.mooring`` is the single seam for reading one mooring YAML
(a ``*.mooring.yaml`` file or the dict parsed from one): ``load`` (validates,
raises ``MooringError`` on an invalid config), ``check`` (never raises), and
``template`` / ``save`` for the ``init`` stub. Every stage and report receives the
loaded dict rather than re-reading the file. Interpreting that dict — which
entries to process, the position — is the caller's job, through
``instruments.instrument_entries`` and ``location.parse_latlon_with_source``.

.. automodule:: oceanarray.mooring
   :members:
   :undoc-members:

The constants beside them, defined in ``oceanarray.mooring.yaml_keys`` and
``oceanarray.mooring.settings``:

.. autodata:: oceanarray.mooring.yaml_keys.SOURCE_FIELDS
.. autodata:: oceanarray.mooring.settings.OPTIONAL_REPORT_SECTIONS
.. autodata:: oceanarray.mooring.yaml_keys.DEPLOYMENT_CODE_PATTERN
.. autodata:: oceanarray.mooring.settings.SETTINGS_BLOCKS

validation
^^^^^^^^^^
Validate mooring YAML configuration files and check instrument type names.

.. automodule:: oceanarray.mooring.validation
   :members:
   :undoc-members:

.. autofunction:: oceanarray.config.validation.validate_mooring_yaml

blocks
^^^^^^
The ``people:`` and ``source:`` blocks of a mooring YAML: their fields and checks.

.. automodule:: oceanarray.mooring.blocks
   :members:
   :undoc-members:

instruments
^^^^^^^^^^^
The instruments a mooring YAML lists: its entries and inline hardware serials.

.. automodule:: oceanarray.mooring.instruments
   :members:
   :undoc-members:

location
^^^^^^^^
Geographic position of a mooring: parse and format latitude and longitude.

.. automodule:: oceanarray.mooring.location
   :members:
   :undoc-members:

catalog
^^^^^^^
The sensor catalog a mooring YAML names: what each instrument is, by serial.

.. automodule:: oceanarray.mooring.catalog
   :members:
   :undoc-members:

I/O and shared tools
---------------------

readers
^^^^^^^
``oceanarray.readers.read(path)`` reads one raw instrument file to a canonical
dataset: it sniffs the file content (never the suffix) to pick the format, finds
the Nortek ``.hdr`` beside a data file, and dispatches to the per-format module
(``sbe``, ``nortek``, ``rodb``, ``oceansites``, ``netcdf``). An oceanarray netCDF
is returned unchanged; an OceanSITES netCDF is read to oceanarray names. A known
``file_type=`` overrides the sniffer.

.. automodule:: oceanarray.readers
   :members:
   :undoc-members:

.. automodule:: oceanarray.readers.oceansites
   :members:
   :undoc-members:

.. automodule:: oceanarray.readers.rodb
   :members:
   :undoc-members:

.. automodule:: oceanarray.readers.adcp_geometry
   :members:

netcdf writer
^^^^^^^^^^^^^
``oceanarray.writers.write(ds, path)`` is the single write seam used by every
processing stage: zlib-compressed CF-NetCDF, cleaned attributes (``None`` dropped
with a warning), numbers in the global attributes stored at the variables'
precision (``float32``, ``int32``; positions stay double), a pinned float64 time
encoding, and an atomic write. A bare
``ds.to_netcdf()`` skips all of this — no compression, no attribute cleaning, no
pinned time — so use ``write`` for pipeline output.

.. automodule:: oceanarray.writers.netcdf
   :members:
   :undoc-members:

rapid interpolation
^^^^^^^^^^^^^^^^^^^
Physics-informed vertical interpolation (RAPID array scheme).

.. automodule:: oceanarray.pipeline.gridders.rapid_interp
   :members:
   :undoc-members:

climatology
^^^^^^^^^^^
Hydrographic profiles prepared as a climatology for ``rapid_interp``.

.. automodule:: oceanarray.pipeline.gridders.climatology
   :members:
   :undoc-members:

filters
^^^^^^^
Time filters applied to a series before it is gridded.

.. automodule:: oceanarray.pipeline.gridders.filters
   :members:
   :undoc-members:

physics
^^^^^^^
Seawater and current formulas shared by the readers, the pipeline and the report
pages, including depth ↔ sea-pressure conversion.

.. automodule:: oceanarray.physics
   :members:

history
^^^^^^^
The ``history`` attribute: each stage and reader appends one timestamped entry.

.. automodule:: oceanarray.history
   :members:

storage dtypes
^^^^^^^^^^^^^^
The smallest dtype that holds each variable when a file is written.

.. automodule:: oceanarray.writers.dtypes
   :members:
   :undoc-members:


logger
^^^^^^
Logging set-up, the stage log files and the console status lines.

.. automodule:: oceanarray.logger
   :members:
   :undoc-members:

paths
^^^^^
Path resolution helpers for raw and processed directory trees.

.. automodule:: oceanarray.paths
   :members:
   :undoc-members:

Shared modules
--------------

Public modules that several subpackages import.

site stacks
^^^^^^^^^^^
One site's deployment stacks joined end to end in time.

.. automodule:: oceanarray.pipeline.concat
   :members:

masking
^^^^^^^
Which flagged values the pages and the grid hide.

.. automodule:: oceanarray.pipeline.masking
   :members:

mask rules
^^^^^^^^^^
``mask_flags`` rules: which flag values are hidden, per variable.

.. automodule:: oceanarray.mask_rules
   :members:

sensor records
^^^^^^^^^^^^^^
One sensor record per instrument (``SENSOR_<type>_<serial>``).

.. automodule:: oceanarray.pipeline.sensors
   :members:

provenance
^^^^^^^^^^
Which oceanarray wrote a file: its version on every file.

.. automodule:: oceanarray.provenance
   :members:

originator flags
^^^^^^^^^^^^^^^^
An originator's flag words and the flags they translate to.

.. automodule:: oceanarray.originator_flags
   :members:

unit tables
^^^^^^^^^^^
oceanarray's view of the family units tables.

.. automodule:: oceanarray.config.unit_tables
   :members:

labels
^^^^^^
Labels for figures and pages: the name from the registry, the unit from the data.

.. automodule:: oceanarray.config.labels
   :members:

site analysis
^^^^^^^^^^^^^
A site's gridded record over the years: display averaging, anomalies, medians.

.. automodule:: oceanarray.analysis.site
   :members:

site figures
^^^^^^^^^^^^
Sections over the years and profiles per deployment.

.. automodule:: oceanarray.plotters.site
   :members:

flag figures
^^^^^^^^^^^^
The quality-flag strip: oceanarray's flags beside the originator's.

.. automodule:: oceanarray.plotters.flags
   :members:

Nortek reader
^^^^^^^^^^^^^
Nortek header parsers and variable normalisers.

.. automodule:: oceanarray.readers.nortek
   :members:

Sea-Bird reader
^^^^^^^^^^^^^^^
Sea-Bird raw-file helpers.

.. automodule:: oceanarray.readers.sbe
   :members:

Instrument processing
----------------------

stage 1 — standardisation
^^^^^^^^^^^^^^^^^^^^^^^^^^
Convert raw instrument files (SeaBird, RBR, Nortek, RDI) to CF-NetCDF.
Faithful to raw data; no QC.

.. automodule:: oceanarray.pipeline.stage1
   :members:
   :undoc-members:

raw files
^^^^^^^^^
Find and read one instrument's raw file as stage 1 does: the recovery-file naming
convention for a missing ``filename``, the Nortek header, and the calibration metadata
only the raw header holds.

.. automodule:: oceanarray.pipeline.raw_files
   :members:

stage 2 — trimming and clock correction
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Trim to the deployment window; apply linear clock-offset/drift correction.

.. automodule:: oceanarray.pipeline.stage2
   :members:
   :undoc-members:

stage 3 — QC, rotation, and derived variables
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
Apply QC flags, rotate ADCP velocities to ENU, apply magnetic declination
correction, and compute derived quantities (salinity, density, speed/direction).

.. automodule:: oceanarray.pipeline.stage3
   :members:
   :undoc-members:

pressure
^^^^^^^^
Pressure interpolation helpers (HAB computation, gap-filling). ``pressure_from_depth`` and
``depth_from_pressure`` moved to :mod:`oceanarray.physics`, the originator's bin
geometry to :mod:`oceanarray.readers.adcp_geometry`.

.. automodule:: oceanarray.pipeline.pressure
   :members:
   :undoc-members:

qc
^^
QARTOD quality-control tests.

.. automodule:: oceanarray.pipeline.qc
   :members:
   :undoc-members:

coordinate
^^^^^^^^^^
Coordinate system transformations (BEAM → XYZ → ENU, magnetic declination).

.. automodule:: oceanarray.pipeline.coordinate
   :members:
   :undoc-members:

calibration (caldip)
^^^^^^^^^^^^^^^^^^^^
Calibration-dip correction, applied at the front of Stage 3 (see :doc:`methods/calibration`).
Reading a caldip cast, finding the dips and reducing a dip to an offset or slope are implemented; applying still raises
``NotImplementedError``.

.. automodule:: oceanarray.pipeline.calibration
   :members: apply_caldip

.. automodule:: oceanarray.pipeline.calibration.caldip
   :members:

.. automodule:: oceanarray.pipeline.calibration.dips
   :members:

.. automodule:: oceanarray.pipeline.calibration.stops
   :members:

ADCP QC
^^^^^^^
ADCP QC steps: bins in the seabed or surface sidelobe zone, and velocity checks.

.. automodule:: oceanarray.pipeline.qc.adcp
   :members:
   :undoc-members:

stamp
^^^^^
Mark stage files written before the ``processing_stage`` marker existed
(``oceanarray stamp FILE... --declare N``).

.. automodule:: oceanarray.pipeline.stamp
   :members:

Mooring processing
-------------------

stack
^^^^^
Interpolate multiple instruments onto a common time grid and stack into a
single mooring dataset (``oceanarray run``, or :func:`oceanarray.stack` on datasets).

.. automodule:: oceanarray.pipeline.stack
   :members:
   :undoc-members:

grid
^^^^
Interpolate stacked mooring data onto a regular pressure grid
(``oceanarray run MOORING``, or :func:`oceanarray.grid` on a stack).

.. automodule:: oceanarray.pipeline.grid
   :members:
   :undoc-members:

OceanSITES export
^^^^^^^^^^^^^^^^^
``oceanarray.export(mooring_path, paths)`` (``oceanarray export``) writes a mooring's stage-3 files
and grid as OceanSITES 1.4 files; see :doc:`methods/oceansites_export`.
``to_oceansites`` is the conversion it uses, for a dataset already in hand; it writes
nothing.

.. automodule:: oceanarray.pipeline.export
   :members:

.. automodule:: oceanarray.pipeline.oceansites
   :members:

dataset
^^^^^^^
xarray conveniences the pipeline stages share.

.. automodule:: oceanarray.pipeline.dataset
   :members:
   :undoc-members:

clock offsets
^^^^^^^^^^^^^
Clock offsets and lag correlation across a mooring's instruments.

.. automodule:: oceanarray.analysis.clock.offsets
   :members:
   :undoc-members:

deployment window
^^^^^^^^^^^^^^^^^
When each instrument entered and left the water, from its temperature record.

.. automodule:: oceanarray.analysis.clock.deployment
   :members:
   :undoc-members:

Configuration
-------------

parameters
^^^^^^^^^^
Global processing parameters (QC thresholds, grid defaults, file paths,
variable registry).

.. automodule:: oceanarray.config.parameters
   :members:
   :undoc-members:

Analysis
---------

hydrography
^^^^^^^^^^^
Salinity calculation, isopycnal tracking, cold-regime detection, and dataset
differencing.

.. automodule:: oceanarray.analysis.hydrography
   :members:
   :undoc-members:

derived
^^^^^^^
Quantities a report page derives once from its product (position, potential
temperature and density, speed and direction, N², knockdown inputs, seabed
pressure) and passes to every figure that needs them; never written to a product.

.. automodule:: oceanarray.analysis.derived
   :members:

spectral
^^^^^^^^
Gonella rotary spectra, Welch PSD, and continuous wavelet transforms.

.. automodule:: oceanarray.analysis.spectral
   :members:
   :undoc-members:

Plotters
---------

primitives
^^^^^^^^^^
Tier-1 data-agnostic plot primitives (array-in / Figure-out).

.. automodule:: oceanarray.plotters.primitives
   :members:
   :undoc-members:

colorbars
^^^^^^^^^
Discrete colorbar bounds and ticks, and a colorbar with its unit above.

.. automodule:: oceanarray.plotters.colorbars
   :members:
   :undoc-members:

ticks
^^^^^
Tick choices the default locators do not make, such as compass directions.

.. automodule:: oceanarray.plotters.ticks
   :members:
   :undoc-members:

helpers
^^^^^^^
Shared colormap, normalisation, and style helpers used across Tier-2 modules.

.. automodule:: oceanarray.plotters.helpers
   :members:
   :undoc-members:

current
^^^^^^^
ADCP velocity plots: hodographs, current roses, stick plots, depth-time panels.

.. automodule:: oceanarray.plotters.current
   :members:
   :undoc-members:

timeseries
^^^^^^^^^^
Grid and mooring time-series figures: T/S/density pcolormesh, velocity panels,
N² sections.

.. automodule:: oceanarray.plotters.timeseries
   :members:
   :undoc-members:

diagnostic
^^^^^^^^^^
Diagnostic plots: boxplots, clock-alignment checks, deployment-boundary windows.

.. automodule:: oceanarray.plotters.diagnostic
   :members:
   :undoc-members:

hydrography
^^^^^^^^^^^
T-S diagrams and isopycnal overlay figures.

.. automodule:: oceanarray.plotters.hydrography
   :members:
   :undoc-members:

spectrum
^^^^^^^^
Power spectra and rotary spectrum figures.

.. automodule:: oceanarray.plotters.spectrum
   :members:
   :undoc-members:

ts
^^
T-S figures (``fig_ts_*``): instrument, stack, grid, by deployment and site profiles.

.. automodule:: oceanarray.plotters.ts
   :members:
   :undoc-members:

ts_panels
^^^^^^^^^
T-S panels (``plot_ts_*``) and elements (``draw_ts_*``) the T-S figures are built from.

.. automodule:: oceanarray.plotters.ts_panels
   :members:
   :undoc-members:

animation
^^^^^^^^^
Animated GIF output via ``matplotlib.animation``.

.. automodule:: oceanarray.plotters.animation
   :members:
   :undoc-members:
