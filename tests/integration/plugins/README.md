# Plugin simulation IOC

Initial integration fixture for the Safety and DAQ plugins. Uses two simulated
EL7062 CSP axes and EL1008/EL2008 I/O. No physical hardware is supported.
Run from the ioc directory using the same simulation launcher/plant model as
the motion integration IOC, with prefix SIMPLUGIN. Select installed plugin
versions using SAFETY_TEST_VER and DAQ_TEST_VER (defaults 0.0.0_test).

The ramp-down input is active low. DAQ has two channels: duplicated axis 1
setpoint (same-cycle coherence check) and the ramp-down input. The duplicate
is intentional. Startup and runtime behavior remain to be validated in Podman.

The safety plugin is not safety rated; tests are software regression only.
