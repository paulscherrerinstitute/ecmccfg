# ecmccfg

[![Hardware-free tests](https://github.com/anderssandstrom/ecmccfg/actions/workflows/hardware-free-tests.yml/badge.svg?branch=v11.2.4_RC1)](https://github.com/anderssandstrom/ecmccfg/actions/workflows/hardware-free-tests.yml)
[![Jinja tests](https://github.com/anderssandstrom/ecmccfg/actions/workflows/jinja-tests.yml/badge.svg?branch=v11.2.4_RC1)](https://github.com/anderssandstrom/ecmccfg/actions/workflows/jinja-tests.yml)

Configuration and commissioning framework for [ECMC](https://github.com/epics-modules/ecmc),
an EPICS-based realtime motion control and data acquisition module for EtherCAT.

## Main capabilities

- EtherCAT hardware library: PDO/SDO configuration, device options and diagnostics.
- YAML configuration of physical and virtual axes, encoders and PLCs.
- Reusable motor/encoder configurations through [ecmccomp](https://github.com/paulscherrerinstitute/ecmccomp).
- EPICS databases, motor records and caQtDM operator/engineering panels.
- PLC libraries for coordinated motion, including slit and mirror kinematics.
- Plugin and C++ logic configuration, PVT profiles and data acquisition.
- Realtime diagnostics, fast sampler streaming and optional profiling.
- EtherCAT simulation with external Python plant models and automated tests.

## Getting started

Use compatible installed versions of ECMC, ecmccfg and any optional components
or plugins. Start with the [PSI best-practice examples](examples/PSI/best_practice/README.md)
and adapt the startup scripts and YAML to your hardware.

| Resource | Description |
| --- | --- |
| [Motion examples](examples/PSI/best_practice/motion/README.md) | Explicit axis configurations |
| [Hardware-profile examples](examples/PSI/best_practice/motion_hw_profiles/README.md) | Simplified axis configurations |
| [Hardware library](hardware/) | EtherCAT device definitions |
| [PLC library](plc_lib/) | Reusable PLC logic |
| [Manual](https://paulscherrerinstitute.github.io/ecmccfg/manual/) | Setup, configuration and commissioning |

Verify motor currents, feedback scaling, travel limits and input polarity before
enabling motion. Example configurations do not establish machine safety.

## YAML and hardware profiles

Axis and encoder YAML can be processed with ECB or Python/Jinja. Optional
[hardware profiles](documentation/axis-hardware-profiles.md) derive standard
drive, encoder and input mappings from registered hardware.

Both loaders share a native C++ profile resolver; ECB does not require Python
for profile expansion. Explicit YAML settings override defaults. YAML without
profile selectors is passed unchanged to the selected backend. The profile
examples show inherited settings as commented-out YAML for easy inspection.

## Diagnostics and commissioning

Matching ECMC releases provide thread, PLC and plugin timing diagnostics via
`ecmcRTLog`, plus fast sampler streaming via `ecmcSampler`.

Scalar publication staggering defaults to off in ecmccfg. Select
`ASYN_STAGGER=balanced` for workload-aware balancing or `id-based` for
ID-based staggering (`legacy` is an alias). Optional startup-only
`ASYN_GROUP` assignments keep related axes/slaves in the same phase at a common
sampling interval. This does not change the RT cycle or configured sampling
intervals. Compare `MCU-AsynMode` with `ecmcReport(0)` for the applied mode.
Optional asyn timing diagnostics use `ECMC_THREAD_ASYN_PROFILE=1` before
loading ecmccfg.

One-shot online PLC writes require explicit startup permission (`PLC_WRITE=1`).
See [PLC diagnostics](documentation/plc-metadata.md) and the
[manual](https://paulscherrerinstitute.github.io/ecmccfg/manual/) for details.

The experimental [startup validator](scripts/startup_validator/README.md)
checks existing IOC startup scripts offline:

```sh
./scripts/validate-startup startup.cmd
```

## Simulation and tests

Use `SIM=1` for the memory-backed EtherCAT simulation configuration.
See [Python simulation tools](tools/simulation/README.md) and
[IOC integration tests](tests/integration/README.md) for the motion, slit,
hardware-profile, slave inventory and optional Safety/DAQ plugin fixtures.
Physical hardware acceptance tests are separate.

Run the hardware-free suites from the repository root:

```sh
python3 tests/run_tests.py --verbose
python3 tests/run_simulation_checks.py
```

See [test requirements and coverage](tests/README.md). Hardware-free CI does
not establish live IOC behavior, hardware safety or realtime performance.

## Documentation

- [Manual](https://paulscherrerinstitute.github.io/ecmccfg/manual/) and [sources](https://paulscherrerinstitute.github.io/ecmccfg/source/)
- [Release notes](release.md)
- [Historical changelog](Changelog.adoc)

## [License](https://github.com/paulscherrerinstitute/ecmccfg/blob/master/LICENSE)

This program is free software; you can redistribute it and/or modify
   it under the terms of the GNU General Public License as published by
   the Free Software Foundation; either version 3 of the License, or
   (at your option) any later version.

This program is distributed in the hope that it will be useful,
   but WITHOUT ANY WARRANTY; without even the implied warranty of
   MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
   GNU General Public License for more details.

You should have received a copy of the GNU General Public License
   along with this program; if not, write to the Free Software Foundation,
   Inc., 51 Franklin Street, Fifth Floor, Boston, MA 02110-1301  USA
