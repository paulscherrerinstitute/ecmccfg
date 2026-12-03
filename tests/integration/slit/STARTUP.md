# Fresh-IOC startup matrix

Run only the dedicated SIM slit IOC, with a fresh process per scenario.
Set TEST_EPICS_FIRST=0 or 1 when starting the fixture. For the healthy
scenario use TEST_PROBE_STATUS=64 and TEST_PROBE_FAULT=0. For the startup
fault scenario use TEST_PROBE_STATUS=8 and TEST_PROBE_FAULT=1 (DS402 fault
status bit). Keep the paired values consistent.

From the repository root, after the IOC starts, run:

    python tests/integration/slit/startup_check.py --prefix SIMSLIT: --order 0 --fault 0

Repeat for order 1 and both fault scenarios. Use the actual IOC prefix.
The check reads the fixture markers, checks the bus, unrelated axes and
PLC progress before starting the Python plant or issuing a reset, and then
exercises both physical axes. It does not restart an IOC itself or run as
part of the standard slit test suite. Startup markers report requested
configuration, not independently measured startup event ordering.
