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
