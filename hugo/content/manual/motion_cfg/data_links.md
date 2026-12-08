+++
title = "Realtime data links"
weight = 25
chapter = false
+++

## Overview

ECMC can connect scalar signals directly to the normal input processing of an
axis, independently of whether the signal comes from EtherCAT hardware, a PLC
variable or another axis. This is useful for virtual feedback, derived encoder
signals, software-generated limit switches and other internal signals.

The link is resolved during configuration. The consumer reads the existing
signal storage (or a resolved reader for computed values) in the normal realtime
cycle. No additional EPICS PV, network transfer, cyclic name lookup or
intermediate PLC-to-EtherCAT buffer is required.

```text
EtherCAT / PLC variable / readable axis value
                   |
           Realtime data link
                   |
        Encoder / monitor / drive input
```

Existing EtherCAT link commands and axis configurations remain supported.

## Configuration command

```text
Cfg.LinkDataToObject(source,destination,conversion)
Cfg.UnlinkDataFromObject(destination)
```

Use these commands in configuration mode, after configuring the destination
axis and selecting the relevant encoder configuration if applicable.

| Source family | Example |
| --- | --- |
| EtherCAT entry | `ec0.s3.Position` |
| EtherCAT bit | `ec0.s3.Inputs.2` |
| Standalone PLC static variable | `plcs.plc0.static.limit` |
| Standalone PLC global variable | `plcs.plc0.global.position` |
| Axis PLC static variable | `plcs.ax2.static.position` |
| Axis PLC global variable | `plcs.ax2.global.position` |
| Readable axis value | `ax1.enc.actpos` |

The destination identifies an existing input slot, for example
`ax2.enc.actpos` or `ax2.mon.lowlim`.

| Conversion | Meaning |
| --- | --- |
| 0 | Native scalar access; floating-point encoder inputs retain their type |
| 1 | Boolean conversion: positive values become 1, zero or negative values become 0 |
| 2 | Exact unsigned integer conversion; negative, fractional, nonfinite or out-of-range values are invalid |

Use an explicit conversion when linking a PLC floating-point value to an
integer or Boolean input.

## Example: PLC-generated encoder feedback

Configure axis 2 and its normal encoder input processing first. The producing
PLC and its variables may be defined later in the startup script.

```iocsh
# After axis 2 is configured:
ecmcConfigOrDie "Cfg.LinkDataToObject(plcs.plc0.global.position,ax2.enc.actpos,0)"

# Load the producer PLC later:
ecmcConfigOrDie "Cfg.CreatePLC(0)"
ecmcConfigOrDie "Cfg.AppendPLCExpr(0)=global.position:=ax1.enc.actpos;"
ecmcConfigOrDie "Cfg.SetPLCEnable(0,1)"

# Optional explicit validation before entering runtime:
ecmcConfigOrDie "Cfg.ValidateConfig()"
```

This example assumes axis 1 exists and PLC 0 is not already created. Adapt the
PLC expression to the required calculation. The destination encoder expects
raw input units; if the PLC supplies engineering units, configure the encoder
scaling, offset and other processing accordingly.

The encoder destination refers to the encoder selected for configuration
(`Cfg.SelectAxisEncConfig`). Normal encoder processing and monitoring remain
in effect.

## Example: software-generated limit input

```iocsh
ecmcConfigOrDie "Cfg.LinkDataToObject(plcs.plc0.static.limit,ax2.mon.lowlim,1)"
```

Define and update `static.limit` in PLC 0. Positive values map to input 1;
zero and negative values map to input 0. The existing limit-switch polarity
and enable settings still determine the interpretation of the input.

{{% notice warning %}}
A data link does not automatically enable a monitor, change switch polarity or
provide an independent safety function. Verify encoder units, direction,
limits, interlocks and failure response before enabling motion. A
software-generated limit is not a substitute for required hardware safety.
{{% /notice %}}

## Example: direct axis-to-axis feedback

A PLC is not necessary when the required signal already exists as a readable
axis value:

```iocsh
ecmcConfigOrDie "Cfg.LinkDataToObject(ax1.enc.actpos,ax2.enc.actpos,0)"
```

Axis 1 must exist when declaring the link. Its actual position is in
engineering units; configure axis 2's encoder scaling to match.

Axes keep their existing execution order. A source axis that has already
executed supplies its current state; otherwise the consumer reads the
previous state. Reciprocal links do not introduce an extra execution pass or
a feedback-loop solver. Identical signal self-links are rejected.

## Difference from the external encoder source

The traditional approach uses the external encoder mode
(`encoder.source: 1`) and writes the axis encoder position from a PLC,
for example:

```text
ax2.enc.actpos := (ax1.enc.actpos + ax3.enc.actpos) / 2;
```

A direct data link instead supplies the normal encoder input slot. Retain
the normal encoder source and configure its scaling and processing
explicitly. These are different mechanisms: a direct link is not an external
trajectory or encoder mode and does not issue motion commands.

## Execution order and producer health

Axis PLCs execute immediately before their own axis. Therefore a same-axis
PLC can supply a value in the same cycle. Standalone PLCs execute after the
axes; their writes become visible to the axes on the following execution.
Other axis PLCs follow the existing axis order.

For PLC-backed inputs, ECMC checks the named producing PLC immediately
before the destination axis executes. The producer must exist, be compiled
and enabled, have no internal or execution error and satisfy its configured
EPICS startup condition.

A slower configured PLC rate or unchanged value is not itself a fault.
This check is not a freshness watchdog and does not prove the PLC has
executed at least once or assigned the variable. Global variables can have
multiple writers; the source path declares which PLC's health is monitored.

If the producer becomes unhealthy, the input read fails and retains the
previous consumer value. The normal encoder, monitor or drive error and
interlock processing determines the motion response. The link does not add
a separate stop policy or automatic restart.

## Startup, validation and unlinking

PLC source names may be declared before the producer PLC is loaded. Final
configuration validation resolves the source and checks that the named scalar
exists. A missing PLC, missing variable or failed compilation prevents entry
into runtime. Pending links are preflighted before installation.

Once resolved, a PLC producer is protected against expression replacement,
reload and deletion while its data is linked. Unlink all dependent inputs
before editing the producer:

```iocsh
ecmcConfigOrDie "Cfg.UnlinkDataFromObject(ax2.enc.actpos)"
```

Unlinking in configuration mode restores the previous binding if it is still
valid. Cancel a pending link in the same way. Unlink before replacing an
existing data link.

## Scope and realtime considerations

- PLC static and global scalar variables and readable axis values are
  read-only link sources.
- EtherCAT and simulation descriptors also support eligible writable output
  slots with native conversion; this does not change PDO direction.
- Array links and generic command destinations are not supported.
- No extra cyclic PLC execution or asynchronous EPICS transport is introduced.
  PLC-backed links add a producer-health check for the destination axis.
- Hardware-free regression tests cover the underlying link mechanism; verify
  the complete IOC configuration and realtime performance on the target system.

Use an ECMC version containing the common scalar data-link implementation.
The existing YAML link fields also accept explicit PLC and axis paths.
For example (partial axis configuration):

```yaml
encoder:
  source: 0
  position: plcs.plc0.static.position
  type: 1
  bits: 64
  absBits: 64
  numerator: 1
  denominator: 1

input:
  limit:
    forward: plcs.ax2.static.fwd
    backward: ax1.drv.enable
```

Both Python/Jinja and ECB generate native data-link commands for these
sources. Encoder position and analog interlock use conversion 0; digital
limit, home and external interlock inputs use conversion 1. Existing
EtherCAT paths retain the legacy commands. Non-EtherCAT sources have no
hardware navigation slave ID. Define the producer variables and configure
scaling, polarity and monitor enables as usual. Source detection is performed during IOC startup, after macro expansion,
using ecmcEpicsEnvSetCalc. A complete source path may therefore also be
provided through a macro, for example `position: ${ENC_SOURCE}`.
Drive outputs and timestamp-specific features remain unchanged.

## Related pages

- [Axis PLC]({{< relref "/manual/motion_cfg/axisPLC.md" >}})
- [YAML axis configuration]({{< relref "/manual/motion_cfg/axisYaml.md" >}})
- [PLC configuration]({{< relref "/manual/plc_cfg/_index.md" >}})
- [ECMC common scalar data-link reference](https://github.com/epics-modules/ecmc/blob/master/documentation/common-data-links.md)
