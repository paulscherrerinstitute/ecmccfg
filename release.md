# 11.2.4 (release candidate)

Changes since 11.2.3:

- Native C++ hardware-profile expansion shared by ECB and Python/Jinja,
  using installed profile data files and registered OPT channel capabilities.
  Explicit YAML overrides take precedence; legacy YAML without selectors is
  passed unchanged to the selected backend.
- Simplified hardware-profile best-practice examples, documented inherited
  defaults, current-master selection, EL70xx/EL72xx limit mappings and
  separate EL7062 CSP/CSV examples. Expanded native and backend parity tests.
- Match ECMC RT logger changes for axis warnings, storage capacity,
  master/slave status and C++ logic diagnostics. Windowed PLC profiling in ns;
  classic plugin and dedicated safety profiling support.
- Improve slit lifecycle and ownership regressions, DS402 fault injection,
  pending motion cancellation, no-replay checks and startup-homing coverage.
- Separate hardware slit acceptance IOC and suite, including an alternative
  ED7062 configuration requiring commissioned scaling.
- Add Safety and DAQ plugin integration and coexistence cases to SIMSLIT.
  Both plugins and their cases are enabled by default in the dedicated test
  fixture; they can be excluded explicitly. Ordinary IOC configurations do
  not automatically load these test plugins.
- Correct the ECMC axis position indicator to show not-at-target, consistent
  with the motor-record indication; correct Servotronix encoder naming to Enc01.
- Improve simulation plant feedback scheduling and auxiliary I/O refreshes.

Use matching ECMC and ecmccomp versions, especially for migrated diagnostic
records and hardware-specific component settings. Offline test coverage is
not a substitute for commissioning or live hardware qualification.

# 11.2.x overview (11.2.0–11.2.3)

Selected changes across this series (not an exhaustive per-tag history):

- Fast sampler records and streaming support; RT logger timing, PLC metadata,
  online write admission and optional profiling.
- Startup-only scalar publication staggering and explicit asyn groups,
  with staggering disabled by default in ecmccfg.
- Optional hardware-profile YAML configuration and expanded hardware examples.
- Extended Ex7062/Ex72xx PDO options, slave identity diagnostics and hardware
  reference documentation.
- Expanded hardware-free configuration, database, UI and ECB/Jinja parity
  tests, plus live IOC simulation and slit regression coverage.

See the [ECMC release notes](https://github.com/anderssandstrom/ecmc/blob/v11.2.4_RC1/RELEASE.md)
for core runtime changes and [GitHub tags](https://github.com/anderssandstrom/ecmccfg/tags)
for exact historical revisions.

# 11.0.0

## Breaking changes

### Redefinition of axis MtnCmd (mbbo string and value more consistent)
Always write a string to this PV.

New definition:
```
record(mbbo,  "${P}${AXIS_NAME}-MtnCmd"){
  info(asyn:READBACK,"1")
  field(DESC, "${AXIS_NAME}: Motion Command")
  field(DTYP, "asynInt32")
  field(OUT,  "@asyn($(PORT),$(ADDR),$(TIMEOUT))T_SMP_MS=$(T_SMP_MS=1000)/TYPE=asynInt32/ax$(AXIS_NO).command?")
  field(ZRST, "NO_COMMAND")
  field(ZRVL, -1)
  field(ONST, "VEL")
  field(ONVL, 1)
  field(TWST, "REL")
  field(TWVL, 2)
  field(THST, "ABS")
  field(THVL, 3)
  field(NIST, "PVT_INTERN")
  field(NIVL, 9)
  field(TEST, "HOME")
  field(TEVL, 10)
  field(VAL,  0)
}
```
Old definition:
```
record(mbbo,  "${P}${AXIS_NAME}-MtnCmd"){
  field(DESC, "${AXIS_NAME}: Motion Command")
  field(DTYP, "asynInt32")
  field(OUT,  "@asyn($(PORT),$(ADDR),$(TIMEOUT))T_SMP_MS=$(T_SMP_MS=1000)/TYPE=asynInt32/ax$(AXIS_NO).command?")
  field(ZRST, "NO_COMMAND")
  field(ZRVL, 0)
  field(ONST, "VEL")
  field(ONVL, 1)
  field(TWST, "REL")
  field(TWVL, 2)
  field(THST, "ABS")
  field(THVL, 3)
  field(FVST, "PVT_REL")
  field(FVVL, 8)
  field(SXST, "PVT_ABS")
  field(SXVL, 9)
  field(SVST, "HOME")
  field(SVVL, 10)
  field(VAL,  0)
}
```

# 10.0.10
* Fix encoder filter handling

# 9.6.7
* Write target.enable also if false
* Add support for encoder calibration by lookup tables

# 9.6.6
* Add wrapper to ecmccomp/applyComponent.cmd (automatically requires ecmccomp)
* Cleanup in PSI best practices.

# 9.6.5
* Unset PLC_MACROS after loadPLCFile.cmd and loadPLCLib.cmd
* Minor updates to manual
* Update ipos4808 cfgs

# Previous versions
See https://github.com/epics-modules/ecmc/blob/master/RELEASE.md
and https://github.com/paulscherrerinstitute/ecmccfg/blob/master/Changelog.adoc
