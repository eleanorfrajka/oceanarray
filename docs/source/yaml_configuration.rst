.. _yaml_configuration:

=====================
The mooring YAML file
=====================

Each mooring is described by one YAML file, ``{mooring_name}.mooring.yaml``. It
holds everything oceanarray needs to process the mooring: what instruments were
deployed and at what depths, when the mooring was in the water, and how to
quality-control the data. It does not choose where files are: the raw-data
folder and the processed folder are given when the pipeline is run
(``raw_dir`` / ``--raw-dir``, see :doc:`files`). Two keys still name a file
relative to this YAML, ``sensor_catalog`` and ``caldip.root``; both are planned to
move to the run. How this file relates to the
other configuration files is on :doc:`configuration_files`.

----

Minimal working example
-----------------------

The following YAML is sufficient to process a mooring that carries one
SeaBird microCAT and one Nortek Aquadopp.  Copy it and fill in the values
for your deployment before running any ``oceanarray`` command.

.. code-block:: yaml

   name: dsG3_1_2026
   waterdepth: 1800
   deployment_time: "2026-04-10T12:00:00"
   recovery_time: "2027-04-15T08:30:00"

   # Position — used for magnetic declination correction
   deployment_latitude: "65 29.84 N"
   deployment_longitude: "009 30.12 W"

   clamp:
     - serial: "26261"
       instrument: microcat
       filename: 26261_recovery.asc
       file_type: sbe-ascii
       hab: 450
       computer_clock_at_recovery: "2027-04-15T08:00:00"
       instrument_clock_at_recovery: "2027-04-15T07:59:48"

     - serial: "400115"
       instrument: aquadopp
       filename: A400115_dsG3.aqd
       file_type: nortek-raw
       header_file: A400115_dsG3.hdr
       hab: 460

----

Mooring-level keys
------------------

These fields appear at the top level of the YAML file and apply to the
mooring as a whole.

.. list-table::
   :header-rows: 1
   :widths: 25 10 15 50

   * - Field
     - Type
     - Required
     - Description
   * - ``name``
     - string
     - Required
     - Mooring identifier, e.g. ``dsG3_1_2026``.  Used in all output file
       names. The mooring's name is always this key, never the YAML's file name
       or folder (see :doc:`configuration_files`).
   * - ``platform_code``
     - string
     - For export
     - The OceanSITES platform (the station, e.g. ``DUNE2``), without ``_``.
       Required by ``oceanarray export``; see :doc:`methods/oceansites_export`.
       Quote it if it could be read as a number.
   * - ``institution``
     - string
     - Optional
     - The institution that ran the mooring; written as the ``institution``
       global attribute by ``oceanarray export``.
   * - ``deployment_code``
     - string
     - Optional
     - The OceanSITES deployment code, ``YYYYMM`` with a month 01–12.  Default:
       the month of ``deployment_time``; ``validate`` warns if the two disagree.
   * - ``waterdepth``
     - number
     - Required
     - Bathymetric water depth at the site in metres; an instrument's depth is
       ``waterdepth - hab``.
   * - ``<field>_source``
     - string
     - Optional
     - Where ``waterdepth``, ``deployment_time``, ``recovery_time``, ``latitude``,
       ``longitude`` or ``cruise`` came from, or why it was corrected (e.g.
       ``waterdepth_source: corrected from the originator's 3047 m ...``).
       Written beside the field in every file, with a stage-1 history line; the
       value used is the field's, as without it.
   * - ``people``
     - mapping
     - Optional
     - The principal investigators and contributors, for data files that name no
       one (RODB files): OceanSITES 1.4 names (``principal_investigator``, ``_email``,
       ``_url``, ``_id``; ``contributor_name``, ``_role``, ``_email``) and
       ``people_source``. Every field gives one entry per person, in order; a role
       two people share is written for each (``"PI; PI"``), and a single role for
       several names goes to the first name only (a warning). Used at stage 1 only
       when the file names no one; a file that names its people keeps them, and the
       block is ignored with a warning.
   * - ``source``
     - mapping
     - Optional
     - Where the data came from: ``doi`` (bare, ``doi:`` or ``https://doi.org/``;
       stored bare), ``citation``, ``license``, ``acknowledgement``, ``references``
       and ``source_note``. Field by field, the file's own value wins; the block
       fills what the file does not say (a warning for a field both give). Written
       as ``source_*`` into every product (see :doc:`oceanarray_format`).
   * - ``sensor_catalog``
     - path
     - Optional
     - What each instrument is, by serial, for its sensor record (relative to
       this file). ``models:`` gives each model's ``long_name``, ``sensor_type``,
       ``sensor_maker`` and their NERC vocabularies (L05, L35), and two
       ``sensor_model`` entries from the SeaVoX device catalogue (L22):
       ``with_pressure`` and ``without_pressure``. ``instruments:`` maps the
       maker's label (``"37-12046"``: SBE 37 MicroCAT 12046) to a ``model``,
       ``pumped`` and ``sources`` (report, ``pdf_page``, ``text``). No
       calibration. Stage 1 looks each MicroCAT up by its serial, then by the
       serial its file states, and writes the model's attributes on the sensor
       record — the ``with_pressure`` entry when the instrument measured pressure
       (values, and at least one flagged good, or none quality-controlled). An
       instrument entry's own ``sensor_model`` wins; the file's value is kept as
       ``originator_sensor_model``, with a warning. OceanSITES does not describe
       sensors; the record follows OG1. Stage 1 does not rerun when the catalog
       changes: ``oceanarray run --force``.
   * - ``deployment_time``
     - ISO-8601 string
     - Recommended
     - When the mooring was deployed (UTC).  Used by stage 2 to trim the
       record.  Format: ``"YYYY-MM-DDTHH:MM:SS"``, e.g.
       ``"2026-05-07T17:05:00"`` means 7 May 2026 at 17:05 UTC.  Without it
       (a WARNING), stage 2 uses the window detected from the records.
   * - ``recovery_time``
     - ISO-8601 string
     - Recommended
     - When the mooring was recovered (UTC).  Used by stage 2 to trim the
       record.  Same format as ``deployment_time``.
   * - ``year``
     - integer
     - Optional
     - Calendar year of deployment start; used in report headers.
   * - ``status``
     - string
     - Optional
     - Mooring lifecycle state: typically ``planned``, ``deployed``, or
       ``recovered``.  Used by ``moordiag`` to select which information to
       display on the diagram (e.g. ``planned`` uses
       ``planned_latitude/longitude`` for the nominal position).
   * - ``deployment_cruise``
     - string
     - Optional
     - Cruise identifier for the deployment leg.
   * - ``deployment_ship``
     - string
     - Optional
     - Vessel name for the deployment.
   * - ``recovery_cruise``
     - string
     - Optional
     - Cruise identifier for the recovery leg. Shown as ``UNK`` in the report
       masthead when absent; the legacy ``cruise`` key is the deployment
       value only, and ``validate`` warns when it stands alone on a
       recovered mooring.
   * - ``recovery_ship``
     - string
     - Optional
     - Vessel name for the recovery. Shown as ``UNK`` in the report masthead
       when absent; the legacy ``ship`` key is the deployment value only.
   * - ``seabed_latitude`` / ``seabed_longitude``
     - string
     - Optional
     - Confirmed anchor position (most accurate).  See
       `Position and latitude/longitude priority`_ below.
   * - ``deployment_latitude`` / ``deployment_longitude``
     - string
     - Optional
     - Ship GPS fix at the time of deployment.
   * - ``planned_latitude`` / ``planned_longitude``
     - string
     - Optional
     - Pre-cruise planned position.  Used by ``moordiag`` only (for
       ``status: planned`` moorings before deployment); not used by
       ``oceanarray`` for magnetic declination.
   * - ``latitude`` / ``longitude``
     - string
     - Optional
     - Generic fallback position if none of the above are set.
   * - ``directory``
     - string
     - Not read
     - **Do not use.**  The raw-data root is a run-time location, not part of the
       mooring YAML; pass it as ``raw_dir`` / ``--raw-dir``. ``validate`` reports
       this key as an ERROR (removed in 0.7.0).
   * - ``qc_ranges``
     - mapping
     - Optional
     - Mooring-wide gross-range (and tilt) thresholds applied in stage 3 to all
       instruments unless overridden at the instrument level.  See `QC ranges`_
       below.
   * - ``qc_spike``, ``qc_flat_line``, ``tilt_qc``
     - mapping
     - Optional
     - Mooring-wide spike, flat-line and tilt thresholds; see `Other QC
       blocks`_ below.
   * - ``caldip``
     - mapping
     - Optional
     - The calibration-dip casts for each end of the deployment and the correction
       scheme; see `Calibration dips`_ below.  Read but not yet applied.
   * - ``stack``
     - mapping
     - Optional
     - ``dt_seconds``: the stack's time step in whole seconds (default 3600).
       ``--dt-seconds`` / ``dt_seconds=`` override it.  Each step takes every
       instrument's nearest sample within ±dt/2; nothing is interpolated in time.
       ``depth_match`` (``depth`` or ``hab``) and ``depth_tolerance_m`` (default
       ``depth``, 50): how ``oceanarray concat`` groups the same depth across
       deployments into one depth (see *Several deployments of a site*); ADCP bins use
       half their bin size instead.  ``mask_flags``: the flags whose values the
       stack and Stack cat pages hide and the grid leaves out (a value is hidden
       when ours or the originator's flag is in it), a list for every variable
       (``[4]``, the default) or a mapping with a ``default`` and exceptions by
       variable name or ``velocity`` (``{default: [4], velocity: [3, 4]}``);
       ``--mask-flags`` / ``mask_flags=`` override it. The stack file keeps every
       value either way.
   * - ``grid``
     - mapping
     - Optional
     - ``pmin``, ``pmax``, ``dp``: the grid's pressure levels in dbar
       (default 200, 1000, 20). ``--pmin`` / ``--pmax`` / ``--dp`` override them.
       ``pmax`` must be above ``pmin``.  ``mask_flags``: flags the grid leaves out
       on top of the stack's ``mask_flags``; it may only add (``validate`` refuses
       one that drops a flag the stack hides).
   * - ``report_sections``
     - mapping
     - Optional
     - Optional report sections to turn on, keyed by page. Only ``grid: [overflow]``
       exists today (the grid report's Overflow section, off by default). Set it in the
       mooring YAML.
   * - ``spectrum_markers``
     - mapping
     - Optional
     - Extra periods marked on the grid report's temperature and rotary spectra,
       label → period with its unit (``s``, ``min``, ``h`` or ``d``), e.g.
       ``{"4 d": "4 d", "S2": "12 h"}``. M2, K1 and the inertial period are always
       marked; the captions name the extra ones, and those outside the periods
       shown. ``validate`` reports a period it cannot read.

The ``stack:`` and ``grid:`` blocks configure ``oceanarray run`` (and
``oceanarray.run``); the per-instrument ``stack: false`` flag one level down is a
different key. From Python, ``oceanarray.mooring.load(mooring_path)`` returns the
mooring YAML as a dict; the verbs take the path (``oceanarray.run(mooring_path, paths)``).

----

Instrument entries (the ``clamp`` list)
----------------------------------------

Each physical instrument on the mooring appears as one entry under the
``clamp`` key.  Entries are processed in the order they appear; ``oceanarray``
does not re-order them by depth.

Fields required for processing
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 25 10 65

   * - Field
     - Type
     - Description
   * - ``serial``
     - string
     - Instrument serial number.  Used in all output filenames, NetCDF
       attributes, and report links.  Use a bare number string, e.g.
       ``"26261"``.  A trailing ``*`` is allowed (stripped from filenames).
       See `Inline hardware and instruments`_ for the special comma
       convention used for ADCPs on floats.
   * - ``instrument``
     - string
     - Instrument type.  Controls the raw-file subdirectory, the output
       subdirectory, which processing code paths are activated, and the
       instrument-type column in reports.  See `The instrument field`_ for
       the full list of valid values.
   * - ``filename``
     - string or ``null``
     - Raw data filename, relative to
       ``{raw_dir}/{mooring}/{instrument}/``.
       **Recommended naming convention**: ``{serial}_recovery.<ext>``
       (e.g. ``26261_recovery.asc``, ``9415_recovery.dat``).
       If omitted or set to ``null``, ``oceanarray`` will try to locate the
       file automatically using the conventions in the table below — if a
       match is found, processing proceeds; if not, the instrument is skipped
       with a diagnostic message listing the paths tried.

       .. list-table:: Auto-detected filename conventions
          :header-rows: 1
          :widths: 25 30 20 25

          * - ``instrument`` value
            - Condition
            - Filename tried
            - ``file_type``
          * - ``microcat``
            - serial < 6000
            - ``{serial}_recovery.asc``
            - ``sbe-ascii``
          * - ``microcat``
            - serial ≥ 6000
            - ``{serial}_recovery.hex``
            - ``sbe-hex``
          * - ``tr1050``
            - any
            - ``{serial}_recovery.hex``
            - ``rbr-hex``
          * - ``rbrsolo``, ``rbrduet``, ``seapoint``
            - any
            - ``{serial}_recovery.rsk``
            - ``rbr-rsk``
          * - ``aquadopp`` / ``nortek``
            - serial < 400000
            - ``{serial}_recovery.dat`` (+ ``.hdr``)
            - ``nortek-ascii``
          * - ``aquadopp`` / ``nortek``
            - serial ≥ 400000
            - not auto-detected — set ``filename`` explicitly
            - —
          * - ``ADCP``
            - any
            - ``{serial}_{mooring}_recovery.000``
            - ``rdi-raw``

       A trailing ``*`` in the serial field is stripped before building the
       filename (e.g. ``serial: 13560*`` → tries ``13560_recovery.asc``).
       Searched directories (in order):
       ``{raw_dir}/{mooring}/{instrument}/``, then ``{raw_dir}/{mooring}/``.

   * - ``file_type``
     - string
     - Reader type passed to seasenselib.  See
       `Valid file_type values`_ below.
       Can be omitted when ``filename`` is also omitted — the auto-detection
       logic sets ``file_type`` to match the discovered file.
   * - ``hab``
     - number
     - Height above bottom in metres.  Used for pressure interpolation,
       mooring diagram positioning, and vertical ordering in the stack and
       grid.  See `HAB — height above bottom`_ for what happens if this
       field is missing.

Optional fields
~~~~~~~~~~~~~~~

.. list-table::
   :header-rows: 1
   :widths: 30 10 60

   * - Field
     - Type
     - Description
   * - ``header_file``
     - string
     - Path to the header file, relative to the instrument raw directory.
       **Required for Nortek Aquadopps** — used to recover the
       beam-to-XYZ transformation matrix.  For older Aquadopp units supply
       the ``.hdr`` file (e.g. ``9920_recovery.hdr``); for 400### serial
       units supply the string-data CSV (e.g.
       ``converted_raw/A400115005_400115_dsG3/String Data.csv``).
   * - ``clock_offset``
     - number
     - Constant time shift in seconds applied to the entire record.
       Positive means the instrument clock was slow (behind UTC), so
       the correction adds time.  Omit if the offset is negligible or
       unknown.  For linear drift correction, use
       ``computer_clock_at_recovery`` / ``instrument_clock_at_recovery``
       instead.
   * - ``computer_clock_at_recovery``
     - ISO-8601 string or ``unknown``
     - GPS/computer time read at the moment of recovery comparison.
   * - ``instrument_clock_at_recovery``
     - ISO-8601 string or ``unknown``
     - Instrument's internal clock time read at the same moment.
       If either value is ``unknown``, clock drift correction is skipped
       for this instrument.  See `Clock correction`_ below.
   * - ``pressure_qc``
     - integer
     - QARTOD flag (1–4) forced onto all pressure values for this
       instrument.  Set to ``4`` to mark pressure as bad/absent (e.g.
       the pressure sensor failed or the instrument type has no pressure
       sensor).
   * - ``qc_ranges``, ``qc_spike``, ``qc_flat_line``, ``tilt_qc``
     - mapping
     - Per-instrument QC overrides.  Same structure as the mooring-level
       blocks; instrument-level values override mooring-level values for the
       same variable.
   * - ``data_mode``
     - string or mapping
     - OceanSITES data mode after a manual review: one letter for all the
       instrument's variables, or ``{variable: letter}``, with ``P``
       (provisional, the default) or ``D`` (delayed mode).  ``D`` is refused by
       the export unless the stage-3 file records the calibration-dip
       correction.
   * - ``skip``
     - boolean
     - Set to ``true`` to skip this instrument entirely during processing.
       The entry is retained in the YAML for documentation purposes.
   * - ``skip_reason``
     - string
     - Free-text explanation for why the instrument is skipped.  Displayed
       in reports alongside the skipped indicator, e.g.
       ``"pressure sensor failed at deployment"``.
   * - ``file_type: TBD``
     - string
     - Special sentinel value indicating no data file exists yet.
       Processing is skipped; the instrument appears in reports as pending.
   * - ``stack``
     - boolean
     - Set to ``false`` to keep this instrument out of the stack and grid
       while still processing it through Stages 1–3 and its instrument
       report (reference data, e.g. a low-passed RODB ``.lowedt`` file).
       The stack records it in its ``instruments_excluded`` attribute.
       Default ``true``.  A low-passed file reaching the stack without it is
       omitted with an error naming this key.
   * - ``units_override``
     - mapping
     - Corrects a file whose ``units`` attribute is wrong, as
       ``{variable: units}``, e.g. ``{conductivity: mS/cm}`` for a file that
       labels mS/cm values ``S/m``.  Applied in Stage 1 before the units pass;
       the stated value is kept in the variable's ``units_override_from``
       attribute.  For ``oceansites`` and ``rodb`` files Stage 1 checks each
       variable's median against the registry's valid range and refuses the
       instrument, naming this key, when the stated units look wrong.
       An entry can also be ``{units: <units>, reason: <text>}``, e.g.
       ``{pressure: {units: kPa, reason: "ERDDAP labels decibars; values are
       ten times the deployed depth"}}``; the reason is kept in the variable's
       ``units_override_reason`` attribute.  When the corrected units are not the
       canonical ones (``kPa`` for pressure), the units pass converts the values
       and records ``units_converted_from`` and ``units_conversion_factor``.
   * - ``sensor_model``, ``sensor_model_source``
     - string
     - The instrument's model (``SBE 37-SMP``) and where it came from (required with
       the model). Fills the sensor record's ``sensor_model`` when the file names
       none, and replaces a file's model with a warning (the file's stays as
       ``originator_sensor_model``).

Additional fields
~~~~~~~~~~~~~~~~~

``sample_interval_seconds``
   Nominal sampling interval in seconds.  Used by ``oceanarray`` in HTML
   reports (shown in instrument metadata cards and compared against the
   actual computed sampling interval) and by ``moordiag`` for the mooring
   diagram.  Does not affect any data processing.

``label``
   Short human-readable name for the instrument, e.g. ``"SM-p"`` or
   ``"Aquadopp"``.  Used by ``moordiag`` for diagram labels and may be used
   by ``oceanarray`` as a legend label in plots.

``clamp_id``
   The clamp position on the mooring line.  Used by ``moordiag``; oceanarray
   records it on each instrument's files (the ``clamp_id`` attribute).

Fields used only by moordiag (ignored by oceanarray)
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

The following fields are read by the ``moordiag`` mooring diagram package
and are ignored by ``oceanarray``: ``image``, ``position``,
``hardware_type``, ``category``, ``component_id``, ``length``, ``repeat``.
They may safely remain in the YAML alongside the processing fields.

----

The ``instrument`` field
------------------------

The ``instrument`` field in each ``clamp`` entry does four things:

1. **Raw-file subdirectory**: ``oceanarray`` looks for raw files in
   ``{raw_dir}/{mooring}/{instrument}/``.
2. **Output subdirectory**: stage NC files are written to
   ``{proc_dir}/{mooring}/{instrument}/``.
3. **Processing code path**: the value activates instrument-specific
   processing.  For example, ``aquadopp`` triggers velocity rotation and
   tilt QC; ``microcat`` triggers salinity derivation from conductivity,
   temperature, and pressure.
4. **Report rendering**: the value appears as the instrument-type label in
   HTML reports.

Valid values and their descriptions:

.. list-table::
   :header-rows: 1
   :widths: 20 25 55

   * - Value
     - Instrument
     - Reader families accepted by ``file_type``
   * - ``microcat``
     - SeaBird SBE37 CTD
     - ``sbe-cnv``, ``sbe-ascii``, ``sbe-hex``, ``oceansites``, ``rodb``
   * - ``sbe56``
     - SeaBird SBE56 temperature logger
     - ``sbe-cnv``
   * - ``sbe16``
     - SeaBird SBE16plus CTD
     - ``sbe-cnv``, ``sbe-hex``
   * - ``rbrsolo``
     - RBR Solo temperature logger
     - ``rbr-rsk``, ``rbr-dat``
   * - ``rbrduet``
     - RBR Duet CT (conductivity + temperature)
     - ``rbr-rsk``, ``rbr-dat``
   * - ``aquadopp``
     - Nortek Aquadopp current meter
     - ``nortek-raw``, ``nortek-ascii``, ``nortek-csv``
   * - ``currentmeter``
     - Point current meter delivered already processed (e.g. an Aanderaa RCM
       from an OceanSITES or RODB archive)
     - ``oceansites``, ``rodb``
   * - ``ADCP``
     - RDI WorkHorse broadband ADCP, or an ADCP profile already processed by
       its originator; ``orientation: up`` or ``down`` is required
     - ``rdi-raw``, ``oceansites``, ``rodb``
   * - ``tr1050``
     - Turner TR-1050 fluorometer/turbidity
     - ``rbr-matlab``, ``rbr-hex``
   * - ``seapoint``
     - Seapoint turbidity sensor
     - ``rbr-rsk``, ``rbr-dat``

Custom values are allowed if used consistently: the string becomes a
subdirectory name, so avoid spaces and special characters.  If you use
a custom value, ensure every instrument entry in the YAML that shares the
same instrument type uses the same string.

----

Valid ``file_type`` values
--------------------------

.. list-table::
   :header-rows: 1
   :widths: 20 25 20 35

   * - Value
     - Reader
     - Typical instrument
     - Notes
   * - ``sbe-cnv``
     - SeaBird CNV
     - SBE37, SBE56, SBE16
     -
   * - ``sbe-ascii``
     - SeaBird ASCII export
     - SBE37
     -
   * - ``sbe-hex``
     - SeaBird HEX
     - SBE16
     -
   * - ``nortek-raw``
     - Nortek binary AQD
     - Aquadopp
     - Requires a matching ``.hdr`` file; supply path with ``header_file``
   * - ``nortek-ascii``
     - Nortek ASCII export
     - Aquadopp
     -
   * - ``nortek-csv``
     - Nortek CSV string-data export
     - Aquadopp (400### series)
     -
   * - ``oceansites``
     - OceanSITES netCDF (oceanarray reader)
     - MicroCAT, current meter
     - A single-instrument time series already processed by its originator:
       OceanSITES 1.3 (variables on ``TIME, DEPTH``) or the OSNAP variant
       (variables on ``TIME``).  ``TEMP``, ``PSAL``, ``CNDC``, ``PRES``,
       ``UCUR``, ``VCUR``, ``WCUR`` are read; a ``<CODE>_QC`` variable is kept
       as ``<name>_qc_originator``.  Velocities are geographic, so Stage 3
       applies no rotation and no magnetic declination.  An ADCP profile
       (``UCUR``/``VCUR`` on ``TIME, BINDEPTH``) becomes one ADCP on
       ``(time, N_BINS)``: the originator's per-bin ``PRES`` (or per-time bin
       depths, converted with ``gsw.p_from_z``) is kept as ``bin_pressure``
       and not re-derived; ``range`` is the median distance from the head;
       ``PREST``, ``ECUR``, ``HEADING``, ``PITCH``, ``ROLL``, ``EAMP``,
       ``CMAG``, ``PERG`` are read.  A file with only static bin depths gets
       its ``bin_pressure`` from the head pressure in Stage 3.  The YAML
       ``orientation`` must agree with the file's ``sensor_orientation`` and
       bin depths.  Any other variable on a second dimension (a file holding
       several depths) is refused by name.
   * - ``rodb``
     - RODB text (oceanarray reader)
     - MicroCAT, current meter
     - RAPID/BODC ``.microcat``, ``.edt`` and ``.lowedt`` files.  Units are
       those documented for each column code (``U``/``V``/``W`` in cm/s,
       converted to m s-1).  An ``.edt`` header's ``MagDeviation`` is recorded
       as ``originator_magnetic_declination`` and not applied again.  A row
       with a fill (``-9999``) in ``YY``, ``MM``, ``DD`` or ``HH`` has no time
       and is dropped (see below).
       An ADCP delivered as one ``.edt`` file per bin is named by one pattern,
       ``filename: <name>_bin*.edt`` (``.lowedt`` sets are not read).  The
       files are joined on ``N_BINS`` with a ``bin_number`` coordinate; a
       missing bin number is warned about.  ``Z`` gives ``bin_depth`` and
       ``bin_pressure`` (``gsw.p_from_z`` at the header latitude), kept through
       Stage 3.  ``-3276.8`` (the RDI bad value in cm/s) is a fill.

       .. code-block:: yaml

          - serial: 20959
            instrument: ADCP
            file_type: rodb
            filename: nocm4_03_2016_20959_bin*.edt
            orientation: down
            hab: 104
   * - ``rbr-rsk``
     - RBR Ruskin SQLite
     - RBR Solo, Duet, etc.
     -
   * - ``rbr-dat``
     - RBR legacy DAT format
     - RBR instruments
     -
   * - ``rbr-matlab``
     - RBR MATLAB export
     - Turner TR-1050 via RBR logger
     -
   * - ``rbr-hex``
     - RBR HEX binary
     - Turner TR-1050, Seapoint via RBR logger
     -
   * - ``rdi-raw``
     - RDI raw binary
     - WorkHorse ADCP
     - Read via ``seasenselib`` (``mhkit[dolfyn]``); no extra install needed.
   * - ``adcp-matlab``
     - ADCP MATLAB export
     - RDI WorkHorse
     -

Whatever the format, a record with no time (an originator's padding of a
record that ended early, or a fill in a time column) is dropped when the file
is read, with a warning naming the file and the count.  Stage 1 records the
count in the ``n_records_without_time`` global attribute and a ``history``
line; a file in which no record has a time is refused.

Originator valid ranges
~~~~~~~~~~~~~~~~~~~~~~~

An ``oceansites`` file's ``valid_min``/``valid_max`` (or ``valid_range``) are
applied only to positions: ``BINDEPTH``, ``DEPTH``, ``PRES`` and
``INSTRDEPTH`` outside the range are set missing.  Originators use an
undeclared 99999 as a fill there, and a wrong position puts data in the wrong
place.  Every other variable keeps its values, because an originator's range
can be wrong: ``ROLL`` with ``valid_min`` 0, or ``CNDC`` with a ``valid_max``
of 7 (an S/m bound) on values in mS/cm.  A ``history`` line gives the count
per variable, one line for "set missing" and one for "kept"; values kept
outside the range also log a warning.  oceanarray writes its own
``valid_min``/``valid_max`` only where a physical limit is known; the QC
gross-range limits are used for flagging only.

----

Clock correction
----------------

Two methods are available for correcting instrument clock drift.

**Two-timestamp method (recommended)**

At recovery, record the GPS/computer time and the instrument's internal
clock time at the same moment.  Enter both values in the YAML:

.. code-block:: yaml

   computer_clock_at_recovery: "2027-04-15T08:00:00"
   instrument_clock_at_recovery: "2027-04-15T07:59:48"

Stage 2 computes ``drift = computer_time − instrument_time`` and applies a
linear correction over the full deployment record (zero drift at deployment
time, full drift value at recovery time).

**Sign convention**

.. list-table::
   :header-rows: 1
   :widths: 35 15 50

   * - Situation
     - Drift sign
     - Effect
   * - Instrument clock was slow (behind UTC)
     - Positive
     - Stage 2 adds time to make records later
   * - Instrument clock was fast (ahead of UTC)
     - Negative
     - Stage 2 subtracts time to make records earlier

**Constant offset method**

If you know a fixed offset (e.g. the clock was set incorrectly at the
start) but have no recovery comparison, supply ``clock_offset`` in seconds:

.. code-block:: yaml

   clock_offset: 12    # instrument was 12 seconds slow; add 12 s to all times

**Skipping clock correction**

If neither ``clock_offset`` nor the two-timestamp pair is present in the
YAML, no clock correction is applied.  If either clock timestamp is the
string ``unknown`` (or empty), the drift correction is skipped and the
mooring check warns; the stage-2 history says the clock was not read at
recovery.  A correction at recovery more than 120 s
(``parameters.CLOCK_DRIFT_OUTLIER_SECONDS``) from the median of the other
instruments on the mooring is also a warning: check the recovery logsheet.
The deployment page's clock table shows the correction as applied
(computer − instrument), and lists the instruments not read at recovery.

----

QC ranges
---------

Quality control is applied in stage 3, **after** pressure interpolation —
so instruments that receive an interpolated pressure value participate in
the QC tests alongside instruments with native pressure sensors.

The gross-range test uses two nested spans.  **The spans define the
acceptable (non-flagged) range, not the flagged range.**

- Values **within** ``suspect_span`` → flag 1 (pass / good data)
- Values **outside** ``suspect_span`` but **within** ``fail_span`` → flag 3
  (suspect / probably bad)
- Values **outside** ``fail_span`` → flag 4 (fail / bad data)
- NaN values → flag 9 (missing)

For example, ``fail_span: [-2.0, 35.0]`` means temperatures below −2 °C
or above 35 °C are flagged 4 (bad); a temperature of 40 °C would receive
flag 4.

QC flag values follow the OceanSITES / QARTOD convention:

.. list-table::
   :header-rows: 1
   :widths: 10 25 25 40

   * - Flag
     - OceanSITES name
     - QARTOD name
     - When applied
   * - 1
     - Good data
     - Pass
     - Within ``suspect_span`` (or no QC configured for this variable)
   * - 2
     - Probably good data
     - Not evaluated
     - Not used by ``oceanarray``
   * - 3
     - Probably bad data
     - Suspect
     - Outside ``suspect_span`` but within ``fail_span``; also tilt suspect
   * - 4
     - Bad data
     - Fail
     - Outside ``fail_span``; also tilt fail; forced via ``pressure_qc: 4``
   * - 8
     - Interpolated
     - —
     - Pressure values filled by interpolation (``pressure_qc = 8``)
   * - 9
     - Missing value
     - Missing
     - NaN in the underlying data

Define thresholds under the ``qc_ranges`` key as a mapping of variable
name to span pair:

.. code-block:: yaml

   qc_ranges:
     temperature:
       fail_span: [-2.0, 35.0]
       suspect_span: [-1.5, 30.0]
     salinity:
       fail_span: [0.0, 50.0]
       suspect_span: [0.0, 35.5]
     pressure:
       fail_span: [-5.0, 1050.0]
       suspect_span: [-0.5, 1020.0]
     up_velocity:
       fail_span: [-0.5, 0.5]
       suspect_span: [-0.3, 0.3]

**Priority**: if ``qc_ranges`` appears both at the mooring level and within
an instrument ``clamp`` entry, the instrument-level values override the
mooring-level values for that specific variable.  Other variables not
overridden at the instrument level still use the mooring-level thresholds.

Applied thresholds are stored as attributes on each ``*_qc`` variable in
the stage 3 NetCDF file so that the exact configuration can be recovered
from the output file alone.

Commonly useful variables to configure:

.. list-table::
   :header-rows: 1
   :widths: 20 80

   * - Variable name
     - Notes
   * - ``temperature``
     - Adjust for your deployment depth and region (e.g. deep water
       narrows the expected range)
   * - ``salinity``
     - Upper bound near 36.5 for Atlantic; lower in Baltic or Arctic
   * - ``pressure``
     - Upper bound should exceed instrument nominal depth by ~10 %
   * - ``up_velocity``
     - Aquadopp/ADCP vertical velocity; useful for detecting stuck instruments
   * - ``error_velocity``
     - RDI ADCP only (4-beam instruments).  The error velocity is the
       residual from the overdetermined beam solution; large values indicate
       beam contamination, fish echoes, or instrument problems.  Flagged
       bins also propagate to ``east_velocity_qc`` and
       ``north_velocity_qc``.

----

HAB — height above bottom
--------------------------

``hab`` (height above bottom, in metres) is the vertical distance from
the seabed to the instrument's pressure port or measurement point.

It is used for:

- **Pressure interpolation** (stage 3): instruments without an integrated
  pressure sensor (e.g. some Aquadopp configurations) receive a pressure
  value interpolated from the nearest instruments that do have pressure.
  ``hab`` is needed to know where in the water column to interpolate.
- **Mooring diagram positioning** (``moordiag`` package): controls where
  the instrument icon appears on the schematic.
- **Vertical ordering in stack and grid**: instruments are sorted by depth
  (derived from ``hab`` and ``waterdepth``) when building the stack file.

``hab`` is filled from ``hab_bottom`` (downward) or ``hab_top`` (upward) by the
entry's ``orientation`` when it is not given directly; ``oceanarray validate``
raises an ERROR if an instrument states an ``orientation`` but omits the matching
key.  If no ``hab`` can be resolved at all:

- Stages 1 and 2 complete normally.
- Stage 3 will skip pressure interpolation for that instrument if it has
  no native pressure sensor.  A warning is logged identifying the
  instrument by serial number.  The instrument will not contribute to the
  vertically resolved stack and grid: the stack names it in
  ``instruments_omitted`` ("no hab in the mooring YAML"), so a strict run
  (``keep_going=False``) stops before the grid.  ``oceanarray validate``
  warns about such an entry; set ``hab``, or ``stack: false`` to keep it
  out of the stack on purpose.

----

ADCP beam angle
---------------

``beam_angle_deg`` (optional, degrees from the instrument axis, between 0 and 90) on
an ADCP's entry gives the beam angle when the file does not, as for an imported
OceanSITES or RODB file. Stage 3 uses it for the side-lobe zone of ``seabed_qc`` and
``surface_qc`` (:doc:`methods/auto_qc`). A raw RDI or Nortek file gives its own; if
the entry disagrees, the file's is used with a warning. With neither, no side-lobe
zone is flagged and the flag says why.

.. code-block:: yaml

   - instrument: ADCP
     serial: CM173
     file_type: oceansites
     orientation: up
     beam_angle_deg: 20

----

Inline hardware and instruments
--------------------------------

The ``inline`` list describes hardware elements attached to the mooring
line but not in the ``clamp`` list: acoustic releases, floats, rope
sections, shackles, and anchors.  These entries are used by the
``moordiag`` diagram package; ``oceanarray`` ignores hardware-only inline
entries.

An inline entry that also carries ``instrument``, ``filename``, and
``file_type`` fields is treated as an **inline instrument** — typically an
ADCP mounted on a float.  These are processed identically to ``clamp``
instruments.

**Serial with beacon ID**: when an instrument on a float carries both an
instrument serial number and a float beacon ID, enter them separated by a
comma:

.. code-block:: yaml

   inline:
     - serial: "16430, R01-024"
       instrument: ADCP
       filename: 16430_raw.000
       file_type: rdi-raw
       hab_bottom: 12

The first comma-separated token (``16430``) is used as the primary serial
number for filenames and output.  The remainder (``R01-024``) is stored as
the beacon ID.  ``oceanarray validate`` emits a WARNING for any inline
instrument with a comma in the serial so the operator can confirm the
ordering is correct.

For the HAB of an inline instrument, use ``hab_bottom`` if the instrument
faces downward (transducer at the bottom of the housing) or ``hab_top``
if it faces upward.

----

Pending and skipped instruments
--------------------------------

To mark an instrument as not yet available (data file not yet downloaded,
instrument still at sea), use the sentinel value ``file_type: TBD``:

.. code-block:: yaml

   - serial: "99999"
     instrument: microcat
     filename: 99999_recovery.asc
     file_type: TBD
     hab: 200

Processing is skipped for this instrument; it appears in reports as pending.

To skip an instrument that has a data file but should not be processed
(e.g. it was recovered with a fault), set ``skip: true``:

.. code-block:: yaml

   - serial: "26265"
     instrument: microcat
     filename: 26265_recovery.asc
     file_type: sbe-ascii
     hab: 380
     skip: true

----

Position and latitude/longitude priority
-----------------------------------------

Latitude and longitude are used to compute the magnetic declination applied
during Aquadopp coordinate rotation (stage 3).  When multiple position
fields are present, ``oceanarray`` uses the most accurate one:

1. ``seabed_latitude`` / ``seabed_longitude`` — confirmed anchor position;
   highest accuracy.
2. ``deployment_latitude`` / ``deployment_longitude`` — GPS fix from the
   ship at the time of deployment.
3. ``planned_latitude`` / ``planned_longitude`` — pre-cruise planned
   position.
4. ``latitude`` / ``longitude`` — generic fallback.

Only one pair needs to be provided.  Coordinates should be given in
degrees-decimal-minutes format, e.g. ``"65 29.84 N"`` and
``"009 30.12 W"``.  The degrees component for longitude must be
zero-padded to three digits (``009``, not ``9``).

Other QC blocks
~~~~~~~~~~~~~~~

The spike, flat-line and tilt tests take their own blocks, at mooring level or in
an instrument entry, in the units of the variable (see :doc:`methods/auto_qc` for
the defaults):

.. code-block:: yaml

   qc_spike:                  # per variable
     temperature: {suspect_threshold: 2.0, fail_threshold: 6.0}
   qc_flat_line:              # per variable; counts of samples
     pressure: {suspect_n: 3, fail_n: 10, tolerance: 0.001}
   tilt_qc:                   # not per variable; degrees
     suspect_threshold: 30
     fail_threshold: 50

``tilt`` may also be given in ``qc_ranges`` as symmetric spans
(``suspect_span: [-20, 20]``); ``tilt_qc`` takes precedence.

**The blocks are checked when the mooring YAML is read.**  These are ERRORs, so
``oceanarray validate`` reports them and processing refuses the mooring YAML:

- an unknown field (e.g. ``suspect_spn``);
- a span that is not two increasing numbers;
- a threshold that is not a number of 0 or more;
- a sample count that is not a whole number of 1 or more;
- a block that is not a mapping;
- a ``qc_ranges`` variable without a default and without a ``fail_span`` (an
  instrument entry may take the ``fail_span`` from the mooring-level block).

A variable that is not in the registry is only a WARNING (most often a typo):
its thresholds apply if a file has that variable.

----

Calibration dips
----------------

The ``caldip:`` block names the caldip cast for each end of the deployment and the
correction scheme.  The correction itself is not yet applied in stage 3; the block is
checked now so it can be written ahead.

.. code-block:: yaml

   caldip:
     root: ../../caldip_out      # optional; caldip_dir= wins; relative to this file's folder
     deployment: {cruise: msm142_2026, cast: castM4}
     recovery:   {cruise: odb2026, cast: castX}
     scheme: standard            # standard (default) or rapid
     # override:                 # rare: per variable, method and/or which dip to use
     #   conductivity: {method: ramp, use: pre}

- ``deployment`` / ``recovery``: ``{cruise, cast}``; at least one.  One dip is an
  ordinary case (the correction is then a constant).  Each end's file is
  ``<root>/<cruise>/<cast>_caldip.nc``, or anywhere beneath the root with the cruise
  among the folders of its path (caldip's ``proc_calib/<cruise>/cal_dip/``).
- ``scheme``: ``standard`` or ``rapid`` (reproduces the RAPID MicroCAT processing).
  See :doc:`methods/calibration`.
- ``override``: keyed by ``temperature``, ``conductivity`` or ``pressure``; ``method``
  is ``mean``, ``ramp`` or ``slope`` (conductivity only); ``use`` is ``both``, ``pre``
  or ``post``.

Every shape mistake is an ERROR: an unknown key or field, an end that is not
``{cruise, cast}``, a cruise or cast that is not a single folder or file name
(``../x``, ``/tmp``), no end at all, an unknown scheme, method or ``use``, a ``slope`` on
temperature or pressure, or a ``use`` naming a dip the block lacks.

----

Validate your YAML
------------------

Before running any processing, check the YAML for missing fields and
common mistakes:

.. code-block:: bash

   oceanarray validate /path/to/proc/dsG3_1_2026/dsG3_1_2026.mooring.yaml

The validator checks that required fields are present, that ``instrument``
and ``file_type`` values are recognised, the QC blocks (`Other QC blocks`_),
the ``caldip`` block (`Calibration dips`_), ``platform_code`` and ``deployment_code``, and that the YAML can be parsed
without errors.  It also emits warnings for inline instruments with commas
in the serial number so you can confirm the ordering.  It exits 1 on an ERROR;
add ``--strict`` to fail on warnings too.

You can validate multiple files at once:

.. code-block:: bash

   oceanarray validate /path/to/proc/*/*.mooring.yaml

----

From Python
-----------

The same file is read, written and validated from Python through
``oceanarray.mooring``:

.. code-block:: python

   import oceanarray as oa
   from oceanarray import mooring

   # Load one mooring YAML, by its path or by its name in a paths file.
   m = mooring.load("config/moorings/dsG3_1_2026.mooring.yaml")
   m = mooring.load(oa.Paths.from_file("paths.yaml").mooring_path("dsG3_1_2026"))

   # Validate without raising (returns a list of issues).
   issues = mooring.check("config/moorings/dsG3_1_2026.mooring.yaml")

   # Write a commented stub (what ``oceanarray init`` does).
   mooring.save(mooring.template("dsG3_1_2026"), "proc/dsG3_1_2026/dsG3_1_2026.mooring.yaml")

``load`` keeps every key exactly as written and raises ``MooringError`` on an
invalid config; ``check`` never raises.  ``name`` and ``waterdepth`` are
required; ``deployment_time`` and ``recovery_time`` are recommended — if absent,
Stage 2 uses the deployment window detected from the records.
