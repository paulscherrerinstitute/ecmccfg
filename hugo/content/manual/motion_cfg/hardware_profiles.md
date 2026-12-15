+++
title = "Hardware profiles"
weight = 14
chapter = false
+++

## Overview

Hardware profiles are an optional shorthand for axis and additional-encoder YAML using either IOC configuration backend after native expansion. The registered EtherCAT hardware determines standard PDO paths and family-specific defaults. Explicit YAML remains supported and takes precedence over defaults.

## Configure an axis

Add the EtherCAT master and slaves before loading the axis. For example, in the IOC startup script before runtime:

```iocsh
${SCRIPTEXEC} "${ecmccfg_DIR}addMaster.cmd" "MASTER_ID=0"
${SCRIPTEXEC} "${ecmccfg_DIR}addSlave.cmd" "HW_DESC=EK1100,SLAVE_ID=0"
${SCRIPTEXEC} "${ecmccfg_DIR}addSlave.cmd" "HW_DESC=EL7041,SLAVE_ID=1"
epicsEnvSet(DRV_SLAVE,1)
```

Configure the actual motor with `applyComponent.cmd` as appropriate before applying the configuration. The axis YAML can then use:

```yaml
axis:
  id: 1
  type: 1
  mode: CSV
drive:
  slave: $(DRV_SLAVE)
  numerator: 10.0
encoder:
  slave: $(DRV_SLAVE)
  numerator: 1.0
```

This is an excerpt, not a complete motion configuration. Add engineering units, trajectory settings, controller settings where applicable, and verified limits and interlocks. Load the complete file with `loadYamlAxis.cmd` and apply the configuration normally.

The equivalent explicit drive and encoder mappings for this example are:

```yaml
drive:
  type: 0
  control: ec0.s1.driveControl01
  status: ec0.s1.driveStatus01
  setpoint: ec0.s1.velocitySetpoint01
  enable: 0
  enabled: 1
  reset: 1
  warning: 2
  error: [3, 13]
  reduceTorque: 2
  reduceTorqueEnable: true
  numerator: 10.0
  denominator: 32768
encoder:
  type: 0
  source: 0
  position: ec0.s1.positionActual01
  bits: 16
  absBits: 0
  numerator: 1.0
  denominator: 12800
```

## Select hardware

| Key | Meaning | Default |
| --- | --- | --- |
| `drive.slave`, `encoder.slave`, `input.slave` | Registered EtherCAT slave ID | No selector; explicit configuration |
| `drive.master`, `encoder.master`, `input.master` | EtherCAT master ID | Current ECMC_EC_MASTER_ID, otherwise 0; inputs can inherit drive selection |
| `drive.channel`, `encoder.channel`, `input.channel` | One-based channel number | 1; inputs can inherit drive selection |
| `encoder.feedback` | EL7062 feedback selection: openloop or incremental | openloop |
| `input.limit.swap` | Swap the two inherited limit inputs | false |

Selectors accept numeric values or macros, e.g. `$(DRV_CHANNEL=1)`. Drive and encoder may select different slaves. With a drive selector, inputs without a separate slave selector can inherit the drive hardware selection. Explicit input paths override inherited paths.

The native resolver uses registered hardware type and script variant, resolves selectors and merges explicit settings over defaults before the existing backend validates the resulting YAML. Unsupported hardware, channels and drive mode/PDO combinations produce configuration errors.

## Supported profiles and defaults

| Hardware | Channels | Drive mode and denominator | Encoder type | bits / absBits | Encoder denominator |
| --- | --- | --- | --- | --- | --- |
| EL7031/7037/7041/7047 | 1 | CSV: 32768 | Incremental | 16 / 0 | 12800 |
| EL7062 | 1–2 | CSV: 2147483648; CSP: 1048576 | Open-loop or incremental | 32 / 0 | 1048576 |
| EL7201/7211/7221 | 1 | CSV: 2147483648; CSP: 1048576 | Absolute | 32 / 32 | 1048576 |
| EL5042 | 1–2 | Encoder only | Absolute | 32 / application-specific | Application-specific |
| EL5021 | 1 | Encoder only | Incremental | 32 / 0 | Application-specific |
| EL5101 | 1 | Encoder only | Incremental | 16 (32 for 32bit script) / 0 | Application-specific |
| EL5102 | 1–2 | Encoder only | Incremental | 32 / 0 | Application-specific |
| EL5112_ABC, _ABC_DC32, _ABC_DC64 | 1 | Encoder only | Incremental | 32 / 0 | Application-specific |

All encoder profiles default to EtherCAT source 0. EL7062 and EL72xx use DS402 drive control and status; fault reset and status handling are internal to ECMC. EL70xx profiles support CSV only. OPT CSV/CSP variants use registered channel capabilities. POSIF and CST require explicit configuration. EL5112 DC variants change timestamp width, not position width.

Scaling defaults are starting points, not motor nameplate data. Verify encoder counts, motor microstepping, gear ratio and engineering units. Numerators, offsets, tuning and mechanical limits remain application-specific.

## Diagnostics and torque reduction

The EL70xx profile supplies enable bit 0, enabled bit 1, reset bit 1, warning bit 2 and error bits [3, 13] (EL7031/7041) or [3, 7, 13] (EL7037/7047). Torque reduction control bit 2 is linked and enabled by default.

```yaml
drive:
  slave: $(DRV_SLAVE)
  numerator: 10
  reduceTorqueEnable: false
```

This retains the PDO link but disables torque reduction. Verify standby current and holding torque before enabling reduced current, especially for vertical or externally loaded axes. Traditional YAML does not acquire the profile default; a torque reduction bit without an enable flag is linked but disabled by the Jinja backend.

EL5042 supplies channel-specific position and status PDOs, ready bit 2, warning bit 0 and error bits [1, 13]. For a 33-bit absolute encoder, override the width and set the actual absolute bit count and scaling:

```yaml
encoder:
  slave: $(ENC_SLAVE)
  channel: 2
  bits: 33
  absBits: 33
  numerator: 1
  denominator: $(ENC_COUNTS_PER_UNIT)
```

This example assumes all 33 bits represent the absolute position. Choose the actual encoder configuration; PDO width alone does not determine encoder resolution.

## Index homing

For homing sequences 11 and 12, EL5101, EL5102 and EL5112 ABC profiles supply the encoder control/status and latch position PDOs, latch control/status bits 0/0, armCmd 1 and armBits 1. EL5101-0011 oversampling is excluded from scalar index-latch homing.

EL7062 requires incremental feedback for index homing and a configured touch-probe index trigger. The profile selects the second actual position PDO and the channel-specific touch-probe control/status/position PDOs, with latch control/status bits 0/1, armCmd 17 and armBits 5.

```yaml
encoder:
  slave: $(ENC_SLAVE)
  channel: 2
  feedback: incremental
  numerator: 1
  homing:
    type: 11
    position: 0
    latchCount: 1
```

Choose the appropriate homing velocities and other required parameters for the application. For sequences 11 and 12, latchCount defaults to 1 in the shared Jinja templates (first latch event); larger positive values select a later event. Explicit latch fields override the corresponding profile fields.

## Native expansion and installed profiles (v11.2.4_RC1)

Both IOC YAML loaders call `ecmcExpandHardwareProfiles` before the selected configuration backend. YAML without selectors retains its original filename. Profile YAML is expanded into a temporary file under `ECMC_TMP_DIR`; explicit fields override defaults, and the temporary file is removed after processing. The native resolver uses only the C++ standard library and existing IOC interfaces.

Installed `hwProfile*.profile` files are discovered in `ecmccfg_DIR`: exact hardware script first, exact component second, then the most specific matching component pattern in `hwProfiles.index`. The files use simple key=value lines and conditional sections. The native resolver reads registered OPT channel capabilities. Both ECB and Jinja can consume the expanded YAML; full backend parity and IOC testing are required before release.

### EL72xx limit inputs

For OPT scripts, if INFO2=INPUTS is selected, forward defaults to `binaryInputs01.1` and backward to `binaryInputs01.0`. Otherwise, if TP=1, forward defaults to `touchProbeStatus01.15` and backward to `touchProbeStatus01.7` (live input levels, not latch flags). If both PDOs are mapped, Info2 takes precedence. With neither available, supply explicit limit links. EL7211-9014_STD also supports the Info2 mapping. Use `input.limit.swap: true` or explicit links to match actual wiring; verify direction and active levels before enabling motion.

## Compatibility and examples

Existing explicit YAML without hardware selectors is not changed by profile resolution. The shared Jinja latchCount default and optional torque-reduction enable flag also apply to explicit YAML. Mixed explicit and profile-selected sections are supported.

See the [profile-based best-practice examples](https://github.com/anderssandstrom/ecmccfg/tree/v11.2.4_RC1/examples/PSI/best_practice/motion_hw_profiles) alongside the explicit `motion/` examples. Inherited settings are shown as commented-out YAML; uncomment and adapt individual settings to override the defaults. No Python dependency is needed for native expansion when using ECB. Example ONE.0 limit inputs are placeholders, not physical end-stop protection. Validate all limit inputs, direction, scaling, current settings and homing on the real hardware before operation.

See also [Axis YAML configuration]({{< relref "/manual/motion_cfg/axisYaml.md" >}}), [Scaling]({{< relref "/manual/motion_cfg/scaling.md" >}}) and [Homing]({{< relref "/manual/motion_cfg/homing.md" >}}).
