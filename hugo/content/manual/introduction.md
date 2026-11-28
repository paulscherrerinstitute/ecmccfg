+++
title = "Introduction"
weight = 5
chapter = false
+++

This page describes the detailed IOC startup structure and the main classic
entry points. If you want the shortest current path for a new configuration,
start with [Quickstart]({{< relref "/manual/quickstart.md" >}}) and
[Examples]({{< relref "/manual/examples.md" >}}) first. If any naming is
unclear, see [Terminology]({{< relref "/manual/terminology.md" >}}).

## ECMC engineering ecosystem

[ECMC Engineering Studio](https://github.com/anderssandstrom/ecmc_engineering) brings together IOC configuration, virtual commissioning and online diagnostics in a single engineering environment. It works with the existing ECMC, ECMCCFG and ECMCCOMP framework and uses the same startup scripts and YAML configuration files for real and simulated systems.

![ECMC Engineering Studio connecting engineering, simulation and online tools to the common ECMC framework, real EtherCAT hardware and simulated hardware](/images/ecmc-engineering-architecture.svg)

See also [Simulation backend]({{< relref "/manual/general_cfg/ethercat/simulation.md" >}}) and [ecmc_cfg_tool]({{< relref "/manual/motion_cfg/ecmc_cfg_tool.md" >}}) for the runtime tools.

## Principle
For a schematic of the EPICS, realtime-engine and EtherCAT layers, see
[How the layers fit together]({{< relref "/manual/general_cfg/startup/_index.md#how-the-layers-fit-together" >}}).

EtherCAT requires the field bus components (slaves) to be configured on the master.
The master must know about the data exchanges with the slaves, this is referred to as **process image**.

During IOC-startup, the requested configuration is validated against the actually present hardware on the bus.
Mismatches will result in an error, the IOC will _not_ start.

{{% notice warning %}}
Blindly restarting the IOC with only partially working EtherCAT hardware will result in an inoperable IOC. If troubleshooting is needed then check the [knowledge base]({{< relref "/manual/knowledgebase/_index.md" >}}).
{{% /notice %}}

### IOC structure
The startup script has several steps:

1. `require` [ecmccfg](#require-ecmccfg)
2. [configure](#slave-configuration) the slaves on the EtherCAT bus
    - additional configuration
    - adding a physical motor axis
    - adding a virtual motor axis
    - adding synchronization
    - loading a PLC from file

#### require ecmccfg
  ```bash
  require ecmccfg <VERSION>
  ```

#### slave configuration
Each slave on the field bus must be configured for use with ECMC.
For this purpose scripts can be called for:

* **adding** slaves with default configuration
* **adding and configure** while adding
* **applying** a configuration to the previously added slaves

In addition to the ecmccfg scripts, the `ecmccomp` component library can also be used.
Settings are then applied with `applyComponent.cmd`, see the examples below.

##### examples
The `addSlave` is used for simple slaves, a default configuration is automatically applied.
In addition default PVs will be created for the basic slave features, i.e. status.
Most slaves also have PVs created matching the purpose, i.e. inputs will have `bi` records, outputs will have `bo` records for each channel.
This behavior can be modified by arguments.

* add a coupler and slaves
  ```bash
  # slave 0 {EK1100}
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EK1100"
  # SLAVE_ID is automatically incremented
  # slave 1 {EL1018}
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EL1018"
  # skip slaves 2..6
  # slave 7 {EL2008}, with optional SLAVE_ID
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EL2008, SLAVE_ID=7"
  # slave 9 {EL2008}, with optional SLAVE_ID and P_SCRIPT
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EL2008, SLAVE_ID=9, P_SCRIPT=mXsXXX"
  # slave 10 {EL3204}, without default substitutions or slave-status PVs
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EL3204, DEFAULT_SUBS=false, DEFAULT_SLAVE_PVS=false"

  ```

* add more slaves and apply configuration to the slaves
  ```bash
  # slave 8 {EL7037}, configure slave using applyComponent.cmd from ecmccomp module with optional SLAVE_ID.
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,        "HW_DESC=EL7037, SLAVE_ID=8"
  ${SCRIPTEXEC} ${ecmccfg_DIR}applyComponent.cmd   "COMP=Motor-Generic-2Phase-Stepper, MACROS='I_MAX_MA=1000, I_STDBY_MA=500, U_NOM_MV=48000, R_COIL_MOHM=1230'"
  # slave 9 {EL7037}, addSlave, with immediate call off applySlaveConfig
  # slave with global configuration
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,         "HW_DESC=EL7037"
  ${SCRIPTEXEC} ${ecmccfg_DIR}applySlaveConfig.cmd, "CONFIG=-Motor-Nanotec-ST4118L1804-B"
  # slave with local configuration, in this case provided by the module `ECMC_AGIR`
  epicsEnvSet("CFG_ROOT", "${ECMC_AGIR_DIR}/")
  ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,         "HW_DESC=EP7211-0034_ALL"
  ${SCRIPTEXEC} ${ecmccfg_DIR}applySlaveConfig.cmd, "LOCAL_CONFIG=${CFG_ROOT}AM8211_AGIR.cfg"
  ```


##### additional configuration
Optionally, manual modifications can be made to the default configuration.

In order to manually set `binaryOutput01` to `1` at startup, the following can be added to the startup script.
  ```bash
  ecmcConfigOrDie "Cfg.WriteEcEntryIDString(${ECMC_EC_SLAVE_NUM_DIG_OUT},binaryOutput01,1)"
  ecmcConfigOrDie "Cfg.WriteEcEntryEcPath(ec0.s${ECMC_EC_SLAVE_NUM_DIG_OUT}.binaryOutput12,1)"
  ```

##### adding a physical motor axis
Axis configuration is explained in detail in the [motion configuration section]({{< relref "/manual/motion_cfg/_index.md" >}}).
The preferred way to configure axes is with the `yaml` based configuration.
It unifies the way (1) physical axes, (2) virtual axes and (3) synchronization is handled.
YAML and classic loaders create the same native objects. Prefer one axis
configuration path per axis; avoid configuring the same axis twice. Use
`loadYamlEnc.cmd` to add further encoders to the currently configured axis.

  * yaml config
  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd,   "FILE=./cfg/ax1.yaml, DEV=${DEV}, DRV_SLAVE=4, ENC_SLAVE=3, ENC_CHANNEL=01"
  ```
  * classic config
  ```bash
  epicsEnvSet("DEV",      "STEST-MYDEVICE")
  ${SCRIPTEXEC} ${ecmccfg_DIR}configureAxis.cmd,  "CONFIG=./cfg/axis_1"
  ```
{{% notice tip %}}
See [motion best practice]({{< relref "/manual/motion_cfg/best_practice/_index.md" >}}) and [axis YAML]({{< relref "/manual/motion_cfg/axisYaml.md" >}}) for more information.
{{% /notice %}}

##### adding a virtual motor axis
Use `loadYamlAxis.cmd` with `axis.type: virtual` (or `end_effector`) for new
configurations. The YAML loader handles its encoder/trajectory sources and
optional axis PLC. The classic equivalent below remains available:

  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}configureVirtualAxis.cmd,     "CONFIG=./cfg/axis_11_virt"
  ```
{{% notice tip %}}
See [motion best practice]({{< relref "/manual/motion_cfg/best_practice/_index.md" >}}) and [axis YAML]({{< relref "/manual/motion_cfg/axisYaml.md" >}}) for more information.
{{% /notice %}}

##### adding synchronization
  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}applyAxisSynchronization.cmd, "CONFIG=./cfg/axis_1_sync"
  ${SCRIPTEXEC} ${ecmccfg_DIR}applyAxisSynchronization.cmd, "CONFIG=./cfg/axis_11_sync"
  ```
{{% notice tip %}}
See [motion best practice]({{< relref "/manual/motion_cfg/best_practice/_index.md" >}}) and [axis YAML]({{< relref "/manual/motion_cfg/axisYaml.md" >}}) for more information.
{{% /notice %}}

##### loading a PLC from file
The PLC functionality is explained in detail in the [PLC configuration section]({{< relref "/manual/plc_cfg/_index.md" >}}).
ECMC PLCs can be loaded from classical PLC files, from pure yaml files or from a yaml/PLC hybrid.
  * classic PLC-file
  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}loadPLCFile.cmd, "PLC_ID=0, FILE=./plc/homeSlit.plc, SAMPLE_RATE_MS=100"
  ```
  * pure yaml based PLC
  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlPlc.cmd, "FILE=./plc1.yaml"
  ```
  * yaml definition, with classic PLC-file, Note: `file` key in yaml config will overwrite anything in the `code` key!
  ```bash
  ${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlPlc.cmd, "FILE=./plc1File.yaml"
  ```
{{% notice tip %}}
See the [PLC configuration section]({{< relref "/manual/plc_cfg/_index.md" >}})
for syntax, variables, patterns, and function reference, and
[PLC best practice]({{< relref "/manual/plc_cfg/best_practice.md" >}})
for recommended structure and EPICS variable mapping.
{{% /notice %}}

### Complete startup

`require ecmccfg` registers `finalize.cmd` through `atInit`. That hook applies
the configured I/O and starts ECMC when the IOC is initialized. A shell prompt
by itself does not show that initialization happened: look for `iocRun: All
initialization complete`. Some launchers invoke `iocInit` automatically; others
expect it in the startup script. See [startup ordering and readiness]({{< relref "/manual/general_cfg/startup/_index.md" >}})
for `START_EPICS_FIRST` and the motion startup gate.

For `SIM=1`, slave declarations build memory-backed I/O rather than verifying a
physical bus. An external model must provide feedback. This differs from
`MASTER_ID=-1`, which omits the EtherCAT master. See [Simulation backend]({{< relref "/manual/general_cfg/ethercat/simulation.md" >}}).
