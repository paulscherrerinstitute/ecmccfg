# Motion best-practice examples

This directory contains the original, explicit axis and encoder YAML examples.
For a parallel set using hardware profiles, see
[../motion_hw_profiles/](../motion_hw_profiles/README.md).

The two styles configure the same ECMC motion controller. Traditional YAML
specifies the individual EtherCAT entry names; hardware-profile YAML identifies
the registered slave and channel, and ECMCCFG supplies the supported default
PDO mappings at IOC configuration time. Explicit YAML overrides still take
precedence. There is no change to ECMC's real-time code or API.

For example, the explicit drive configuration for an EL7041 includes:

```yaml
drive:
  type: 0
  control: ec0.s$(DRV_SID).driveControl01
  status: ec0.s$(DRV_SID).driveStatus01
  setpoint: ec0.s$(DRV_SID).velocitySetpoint01
  numerator: 10
  denominator: 32768
```

The profile variant can use:

```yaml
drive:
  slave: $(HP_DRV_SID)
  master: 0
  numerator: 10
  denominator: 32768
```

In the copied examples, HP_* selectors are exported with epicsEnvSet before
the corresponding YAML load so the Jinja process can read them. For a simple
fixed topology, numeric selectors may be used instead.

- Hardware profiles require ECMCCFG v11.2.3_RC1 or later with the feature and
  the Jinja configuration backend. Legacy YAML also works with ECB.
- Keep scaling, absolute encoder resolution, limits, polarity, homing,
  tuning, brakes, motor record settings and application-specific overrides
  appropriate for the actual machine. A profile does not replace commissioning.
- Unsupported hardware/PDO variants and PLC-backed virtual axes still use
  explicit mappings.
- The existing examples have not been modified; the parallel directory is
  provided for comparison and migration.

See [hardware profile documentation](../../../../documentation/axis-hardware-profiles.md)
for supported hardware, selector syntax and overrides.

## Commissioning and safety

These examples illustrate configuration patterns, not verified machine limits.
Before enabling motion, verify engineering-unit scaling, encoder direction,
limit-switch assignment and polarity, travel range, motor currents, and
following-error and velocity thresholds on the actual hardware. Where software
limits remain disabled, no validated travel range is assumed; establish it
before enabling motion. Constant ONE links are placeholders, not protective
inputs. Software monitoring is not a substitute for independent safety systems.

The enabled velocity monitoring thresholds are illustrative (including 1080
deg/s for the 720 deg/s EL7062 examples). Adjust to the physical machine.
The autosave example uses degrees and the startup gate; existing saved values
must be checked for unit compatibility before restoring them.
