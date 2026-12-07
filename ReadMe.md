# ecmccfg

A configuration framework for ECMC Motion Control Module for EPICS.

## Documentation
The documentation can be found [here](https://paulscherrerinstitute.github.io/ecmccfg/)

### [Manual](https://paulscherrerinstitute.github.io/ecmccfg/manual/)

### [Sources](https://paulscherrerinstitute.github.io/ecmccfg/source/)

## Experimental startup validation

The offline IOC startup validator is documented in
[scripts/startup_validator/README.md](scripts/startup_validator/README.md).
It checks the existing startup file without introducing another configuration
language or changing IOC runtime behavior. Run it with
`./scripts/validate-startup startup.cmd`.

## RT scalar publication staggering (ECMC 11.2.3)

ECMCCFG startup defaults scalar publication staggering to `off`. To opt in
to balanced staggering, pass `ASYN_STAGGER=balanced` to `startup.cmd`
(or set the environment variable before loading ECMCCFG):

```iocsh
epicsEnvSet("ASYN_STAGGER","balanced")
```

The startup-only planner distributes axis and EtherCAT slave scalar refreshes
according to group size and configured sampling interval. It does not change
`T_SMP_MS`, the RT loop period, waveform hooks or per-cycle asyn callback
dispatch. Related scalar parameters within the same group and sampling
interval retain a common initial phase; forced updates remain immediate.

Use `ASYN_STAGGER=off` to explicitly disable staggering or
`ASYN_STAGGER=id-based` for ID-based axis and slave staggering.
The value `legacy` remains an alias for `id-based`.
ECMCCFG writes the selected mode to `ECMC_ASYN_STAGGER`, which takes precedence over the experimental
`ECMC_ASYN_STAGGER_BALANCED`, `ECMC_ASYN_STAGGER_SLAVES` and
`ECMC_ASYN_STAGGER_AXES` switches. ECMC 11.2.3 RC1 defaults to balanced
staggering when started without ECMCCFG and with all staggering options unset.
ECMCCFG rejects unrecognized modes during finalization and exits before starting runtime.
The `MCU-AsynMode` PV shows the mode configured when `finalize.cmd` runs.
Use `ecmcReport(0)` to see which mode ECMC applied.

For timing measurements only, set `epicsEnvSet("ECMC_THREAD_ASYN_PROFILE","1")`
before loading ECMCCFG (and before IOC initialization). This enables collection
and loads the 48 optional profiling records from `ecmcAsynProfile.db`.
Without this setting, only the standard thread timing records are loaded.
Inspect MCU thread execution, asyn dispatch and scalar workload histogram PVs. The planner estimates scalar refresh counts rather
than actual value-change or callback costs. Waveforms, 1-cycle publication and
unclassified parameter groups are excluded.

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
