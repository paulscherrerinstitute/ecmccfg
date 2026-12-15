+++
title = "Testing and validation"
weight = 69
chapter = false
+++

ECMC and ECMCCFG have separate hardware-free and live IOC regression suites.
Use compatible module versions and follow the linked fixture instructions.

## Offline

From the ECMCCFG repository root:

```sh
python3 tests/run_tests.py --verbose
python3 tests/run_simulation_checks.py
```

CI checks hardware configuration, database expansion, panels, startup
validation and YAML/backend parity. ECMC separately tests controller,
PLC, drive, encoder, sampler and motion lifecycle code using GCC and Clang.
See [ECMCCFG test requirements](https://github.com/anderssandstrom/ecmccfg/blob/v11.2.4_RC1/tests/README.md)
and [ECMC tests](https://github.com/anderssandstrom/ecmc/blob/v11.2.4_RC1/tests/README.md).

## Live fixtures

| Fixture | Coverage |
| --- | --- |
| SIMMOTION | Independent DS402 axes, PLC, I/O, storage and sequencing |
| SIMSLIT | Open/closed-loop motion, master/slave, limits, faults, PVT and recovery |
| Hardware-profile SIM IOC | Startup and generated axis mappings |
| Slave inventory | Device identity and inventory |
| SIMSLIT plugins | Safety, DAQ and coexistence |
| HWSLIT | Separate real-hardware acceptance suite |

See the [integration test index](https://github.com/anderssandstrom/ecmccfg/blob/v11.2.4_RC1/tests/integration/README.md)
for startup and runner instructions. The SIMSLIT fixture loads compatible
Safety and DAQ plugins by default; select individual cases or explicitly
exclude disabled plugins with matching fixture and runner settings.

Live tests issue commands to dedicated test IOCs. Never point a test at
a production IOC. Review the commissioned coordinate system, physical
travel, limits and test profile before real-hardware tests. Offline
tests and simulation do not establish machine safety, actual motor
currents or realtime deadline compliance.
