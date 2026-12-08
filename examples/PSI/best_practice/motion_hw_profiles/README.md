# Motion best-practice examples using hardware profiles

Parallel copy of [../motion/](../motion/README.md), with the same directory
structure, hardware and component configuration, application-specific YAML
parameters and PLCs. The hardware profile selections replace standard drive
and encoder PDO links where supported. Explicit status, control, limits,
latches, calibration, scaling, polarity and safety-related overrides are
retained when appropriate.

Use ECMCCFG v11.2.3_RC1 or later with hardware-profile support, and matching
ECMC/ECMCCOMP installations. Converted startup scripts explicitly choose
Jinja and export HP_* selector macros before the YAML load; regular IOC
macros remain in use for other links. Older module-version pins in the
converted startup scripts have been removed so the installed matching
release is selected. Review the module versions before starting hardware.

| Example | Profile usage |
| --- | --- |
| pvt/el7041_0052 | EL7041 drive and internal encoder |
| stepper_bissc/el7041_el5042 | EL7041 and EL5042 |
| stepper_bissc/el7062_el5042 | EL7062 CSP and EL5042 |
| stepper_bissc_hw_subst | EL7041 and EL5042, substitution-based hardware |
| stepper_bissc_no_mr | EL7041 and EL5042, motor record disabled |
| stepper_incremental/el7047_el5102 | EL7047 and EL5102 |
| stepper_incremental/el7047_el5112 | EL7047 and EL5112 ABC index homing |
| stepper_incremental/ex7062_CSP | EL7062 CSP and incremental encoder |
| stepper_incremental/ex7062_CSV | ED7062 CSV (registered EL7062 component) |
| stepper_openloop_asr | EL7041, autosave/restore |
| stepper_openloop_mr_rtry_bissc | EL7041 and EL5042, motor-record retry |
| syncs/mirror | Physical EL7041/EL5042 axes; explicit virtual axes |
| syncs/slit | Physical EL7041 axes; explicit virtual axes |
| servo/csv | EP7211-0034_STD CSV (registered EL7211_OCT component), absolute encoder |
| smaract/mcs2 | Retained explicit: no MCS2 profile |

The offline parity test `python -m pytest -vv tests/test_motion_profile_parity.py`
compares the generated executable commands for both trees. Only the two exact
legacy warnings for implicit Beckhoff enable/status bits are permitted to disappear
when a profile supplies those bits explicitly.

The original examples are available for reference and comparison. These are
example configurations, not a certification of machine safety or live
hardware operation. Verify all generated links and actual hardware before
enabling motion.

See [axis hardware profiles](../../../../documentation/axis-hardware-profiles.md)
for details.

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
