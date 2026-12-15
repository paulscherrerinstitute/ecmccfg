+++
url = "/manual/general_cfg/pvprocessingrate/"
title = "PV Processing Rate"
weight = 15
chapter = false
+++

## PV Processing Rate:
Normally the the EPICS PVs will update at a lower rate than the EtherCAT master rate. However it's possible to configure the system so that the records update at a custom rate (integer of the EtherCAT rate).

### ECMC_SAMPLE_RATE_MS Macro

The PV sampling rate is controlled by the global ECMC_SAMPLE_RATE_MS macro.
The Macro can be set with the following wrapper:
```
${SCRIPTEXEC} ${ecmccfg_DIR}setRecordUpdateRate.cmd "RATE_MS=1"
```
All records loaded after "setRecordUpdateRate.cmd" is issued will be updated with the new rate.

The rate can be restored with:
```
${SCRIPTEXEC} ${ecmccfg_DIR}restoreRecordUpdateRate.cmd
```
All records loaded after "restoreRecordUpdateRate.cmd" is issued will be updated with the default rate.

### T_SMP_MS

Another alternative is to use the MACROS macro when adding a slave. In this case the T_SMP_MS macro should be set:
```
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,       "SLAVE_ID=12,HW_DESC=EL7031,MACROS='T_SMP_MS=1'"
```
### Triggering of processing in epics layer

For triggering processing with forward links in the EPICS layer a dedicated named ${P}:MCU-Updated can be used. In order to set the FLNK and processing rate the "setProcHook.cmd" should be used.
The command takes two optional macros:
1. PROC_HOOK: The PV that should be triggered, defaults to ''
2. T_SMP_HOOK_MS: Sample rate of the MCU-Updated PV, defaults to EtherCAT rate (if this script is called, otherwise default is same as default for other records).

```
${SCRIPTEXEC} ${ecmccfg_DIR}setProcHook.cmd "PROC_HOOK=TEST:TRIGG.PROC,T_SMP_HOOK_MS=1"
```

## Synchronizing periodic PV publication (asyn groups)

ECMC v11.2.3 introduces optional publication groups in the balanced startup
scheduler. Pass `ASYN_STAGGER=balanced` to ECMCCFG's `startup.cmd` to
distribute scalar axis and EtherCAT slave parameters across RT cycles and
reduce peak callback workload. ECMCCFG defaults to `off`.

To publish related objects in the same RT cycle, assign the same group ID.
For example, add the following to each of two axis YAML configurations:

```yaml
axis:
  id: 1
  asynGroup: 1000
```

Use the appropriate unique axis ID in the second file, but retain
`asynGroup: 1000`. An associated EtherCAT slave can join that same group:

```bash
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd, "HW_DESC=EL5042,SLAVE_ID=3,ASYN_GROUP=1000"
```

The `ASYN_GROUP` macro is also supported by `configureSlave.cmd`.

- Omitted group or `-1`: independent automatic balancing (default).
- IDs `0` through `2147483647`: explicit shared groups; IDs need not be consecutive.
- Axes and slaves share the group ID namespace within an IOC.
- Only eligible scalar parameters with the same sampling period are assigned
  the same publication phase. Different sampling periods remain unchanged.
- All remaining objects are still balanced automatically around the combined
  workload. Very large groups can increase peak callback execution time.

**Asyn group membership is static and cannot be changed at runtime.**
The startup scheduler assigns publication phases once. Change the YAML or
slave macro and restart the IOC to change a group. There is no runtime setter
and no extra cyclic scheduling work. It applies only in balanced mode.
Cycle-rate parameters, forced refreshes and waveform publication retain their
existing behavior. This does not change motion execution or EtherCAT process
data exchange, nor guarantee atomic EPICS record processing or CA delivery.

### Inspecting configured groups

Use the read-only ASCII command to query the configured group of an axis or
EtherCAT slave:

```text
GetAsynGroup(ax1)
GetAsynGroup(ec0.s3)
```

The result is an integer: for example, 1000 for a configured group or -1 for
independent automatic balancing. Malformed object paths are rejected.
The query reports configuration metadata, not object existence, the assigned
publication phase or whether balanced scheduling is enabled. Changing the
configuration requires an IOC restart; there is no runtime group setter.

The IOC shell commands `ecmcGrepParam` and `ecmcReport` include the
`asyn_group` field for axis and slave parameters, including compact reports:

```yaml
name: ax1.enc.actpos
asyn_group: 1000
```

The passive Soft Channel `longin` PVs expose the configured group ID:

- Axis: `$(P)$(AXIS_NAME)-AsynGrpId` (e.g. `TEST:M1-AsynGrpId`).
- Slave: `$(ECMC_P)AsynGrpId` (e.g. `TEST:m0s003-AsynGrpId`).

They are initialized at IOC startup, not backed by asyn, and have no cyclic
callbacks. `ecmc_cfg_tool` reads these PVs directly in the expert panels.
Older IOCs without the PV display unavailable. Treat them as read-only
metadata: site access security can enforce this; writing a record value or
changing an environment variable does not change the active schedule.

### Compact IOC shell report (11.2.4)

```iocsh
ecmcAsynReport
ecmcAsynReport 1 "all"
ecmcAsynReport 2 "1000" "ax*"
```

The read-only command accepts detail 0 (group/phase summary), 1 (objects)
or 2 (parameters), a group filter (`all`, `auto`, `none` or a numeric ID),
and an optional parameter glob. Use `ecmcReport(0)` to verify the applied
staggering mode. These reports describe configuration, not measured
callback costs.
