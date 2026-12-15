+++
title = "Manual"
weight = 1
chapter = true
+++

# ecmccfg

A configuration framework for ECMC Motion Control Module for EPICS.

## Start here

1. Follow the [Quickstart]({{< relref "/manual/quickstart.md" >}}) to bring up one axis using YAML.
2. Read the [Introduction]({{< relref "/manual/introduction.md" >}}) for the IOC startup structure.
3. Use the [motion commissioning path]({{< relref "/manual/motion_cfg/_index.md" >}}) for axis configuration, scaling, direction, homing, motor-record behavior, and autosave.
4. Check the system through the [overview panel]({{< relref "/manual/knowledgebase/panel.md" >}}) and use [Troubleshooting]({{< relref "/manual/knowledgebase/troubleshooting.md" >}}) when behavior differs from expectations.

For terminology such as `axis`, `axis PLC`, `component`, `plugin`, and
`master-less`, see [Terminology]({{< relref "/manual/terminology.md" >}}).

<!-- Preserve links to the former overview headings. -->
<a id="common-tasks"></a>
<a id="main-sections"></a>
<a id="topics"></a>

## Choose the material you need

| Need | Start with |
| --- | --- |
| A working configuration to adapt | [Examples]({{< relref "/manual/examples.md" >}}) and [Best practice]({{< relref "/manual/best_practice.md" >}}) |
| IOC startup or masterless logic (`MASTER_ID=-1`) | [Startup and IOC configuration]({{< relref "/manual/general_cfg/startup/_index.md" >}}) |
| Simulated I/O and external device models (`SIM=1`) | [Simulation backend]({{< relref "/manual/general_cfg/ethercat/simulation.md" >}}) |
| EtherCAT setup and commissioning | [EtherCAT and commissioning]({{< relref "/manual/general_cfg/ethercat/_index.md" >}}) |
| Axis configuration and motion behavior | [Motion]({{< relref "/manual/motion_cfg/_index.md" >}}) |
| PLC logic and EPICS variable exposure | [PLC configuration]({{< relref "/manual/plc_cfg/_index.md" >}}) and [PLC best practice]({{< relref "/manual/plc_cfg/best_practice.md" >}}) |
| Plugins | [Plugins]({{< relref "/manual/plugins/_index.md" >}}) |
| Buffered data, utilities, or command lookup | [Utilities and reference]({{< relref "/manual/general_cfg/utilities/_index.md" >}}) |
| Regression tests and simulation fixtures | [Testing and validation]({{< relref "/manual/testing.md" >}}) |
| Runtime problems or device-specific notes | [Knowledge base]({{< relref "/manual/knowledgebase/_index.md" >}}) |

<a id="recommended-workflow"></a>
<a id="preferred-entry-points"></a>

For startup scripts, follow the [Quickstart]({{< relref "/manual/quickstart.md" >}}) and
[Introduction]({{< relref "/manual/introduction.md" >}}). For individual commands, use the
[script reference]({{< relref "/manual/general_cfg/utilities/script_reference.md" >}}).

## Maintenance

See [Upgrades]({{< relref "/manual/upgrades.md" >}}) for version compatibility and
[Testing and validation]({{< relref "/manual/testing.md" >}}) for regression checks.
PSI-specific [build instructions]({{< relref "/manual/build.md" >}}) are intended for local developers.
