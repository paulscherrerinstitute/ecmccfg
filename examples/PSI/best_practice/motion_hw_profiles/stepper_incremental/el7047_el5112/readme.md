# Index homing with EL7047 and EL5112 ABC

The EL7047 drives a stepper motor in CSV mode. The EL5112 single-channel ABC incremental encoder is the primary encoder; the EL7047 microstep counter is a secondary encoder aligned at startup and after homing.

Use startup.cmd with an EL5112_ABC, EL5112_ABC_DC32 or EL5112_ABC_DC64 hardware variant (ENC_HW_DESC macro, default EL5112_ABC). The position and latch counters are 32-bit in all three variants. DC32/DC64 describe timestamp width. EL5112_AB is not supported by this example.

Homing sequence 11 references on the first index pulse after leaving the backward limit; sequence 12 searches from the opposite limit. The hardware profile supplies position, control, status and latch PDOs, latch control/status bits and arm command. The general homing default supplies latchCount=1.

The example assumes 1 mm/rev and 4096 encoder counts/mm; change the application scaling to match the installation. Verify encoder direction, limit polarity, travel limits, motor currents and protective inputs before enabling motion. ONE links are placeholders, not safety inputs. No physical hardware validation is claimed.
