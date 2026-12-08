# Hardware-profile axis examples

Two example *configuration fragments* are included:

- `el7041/startup.cmd` + `el7041/cfg/axis.yaml` — EL7041 CSV single-channel stepper.
- `el7062/startup.cmd` + `el7062/cfg/axis.yaml` — EL7062 channel 1 in CSV mode.

Run in an IOC initialized with ecmccfg and the matching ECMC version. These are not complete standalone IOC applications.

Both illustrate the intended hardware abstraction:

```yaml
drive:
  slave: $(DRV_SLAVE)
  # channel: $(DRV_CHANNEL=1) # EL7062 only
  numerator: 10.0

encoder:
  slave: $(DRV_SLAVE)
  # channel: $(DRV_CHANNEL=1) # EL7062 only
  # feedback: $(ENC_FEEDBACK=openloop) # EL7062 only
  numerator: 1.0
```

The drive's `velocitySetpoint01`, `driveControl01`, `driveStatus01`,
and the encoder's `positionActual01` come from hardware profiles, rather
than being repeated in the axis YAML. The example hardware profiles also
supply EL7041 CSV drive/encoder denominators 32768/12800 and EL7062 CSV drive/encoder denominators 2147483648/1048576. EL7041 also defaults to enabled torque reduction.
Axis-specific `denominator` values can still override those defaults.

**Safety and verification:** The sample numerical scaling assumes a particular
200-step motor, microstepping setup, and mechanics. Replace it with the
actual motor, microstep settings, gear ratio and engineering units.
Set appropriate motor/drive components (rated current, voltage, resistance,
inductance, and controller parameters) before enabling the drive.

The `ONE.0` limit links are **demonstration placeholders only**; they do
not provide end-stop protection. Replace them with tested hardware limit
inputs and validate polarity before any real movement. For EL7062, `drive.channel` and `encoder.channel` select channel 1 or 2.
The resolver translates the selected channel into PDO suffix `01` or `02`.
Select the same channel for drive and encoder when both belong to the same motor.
Both channels require real hardware verification.

The Jinja renderer selects the shared hardware-family and PDO-variant
templates before axis schema validation. There is no separate Python
hardware resolver. ECB continues to support legacy, fully specified YAML,
but not the new compact slave-selected profile syntax.

These examples have not been validated by an IOC build or hardware test.

See `hugo/content/manual/motion_cfg/hardware_profiles.md` for the complete profile reference.
