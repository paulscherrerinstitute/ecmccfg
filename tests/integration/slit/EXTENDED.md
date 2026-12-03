# Extended verification

Use a dedicated SIM IOC. Set TEST_EC_RATE=1000 or 2000 on startup,
restart between rates, and run from the repository root:

    python tests/integration/slit/extended_check.py --prefix SIMSLIT: --rate 1000 --idle-only --seconds 60 --report test-results/slit/idle-1k.json
    python tests/integration/slit/extended_check.py --prefix SIMSLIT: --rate 1000 --seconds 3600 --report test-results/slit/motion-1k.json

Repeat at 2000 with distinct report names. The report records window-level
execution/latency/period observations in ns, not individual RT cycles.
Use --max-execution-fraction only with a suitable platform-specific budget.
SIM timing includes CA plant overhead and is not a substitute for RT hardware
measurements. The standard suite still assumes its original 1 kHz fixture.

## EtherCAT recovery (dedicated hardware only)

The native SIM fixture does not inject actual EtherLab working-counter/link
loss. The ECMC core has offline domain-health and cumulative-counter tests.
Do not treat simulated drive/encoder faults as physical bus-loss tests.

For a separate approved hardware recovery session, use an unloaded guarded
test rack, establish safe standstill, record domain failure counters and
master health, then have the responsible operator introduce and remove a
controlled bus interruption using the rack's approved procedure. Verify
required-domain health changes, cumulative failure counters increase,
drive commands are safely disabled, no stale target executes after recovery,
and fresh bounded movement succeeds after explicit reset/enable. Repeat
under motion only with a documented rack-specific safety procedure.
No automatic link-disconnect command is provided by this suite.

## Remaining validation

Run CI, the 584 planned standard simulation executions at 1 kHz, the four
fresh startup scenarios, and the separate timing/endurance runs. Actual
bus-loss recovery, hardware timing, and exact cycle-level PID/filter timing
remain qualification tasks. Do not report unexecuted tests as passed.
