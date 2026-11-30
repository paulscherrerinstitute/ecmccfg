# Hardware-free regression tests

Run from the repository root:

```sh
python3 tests/run_tests.py --verbose
```

The runner collects the configuration tests here and the startup-validator
tests in `scripts/startup_validator/tests`. The existing Jinja pytest suite
remains in its separate workflow.

## Configuration fixtures

Keep regression inputs under `tests/fixtures/`, not in mutable lab examples.
The N6 tests use `tests/fixtures/n6/` for YAML and startup/command fixtures.
Edit these deliberately with the relevant test case; changes under
`examples/PSI/lab_setup/N6/` must not silently change test inputs. Production
hardware descriptors, database templates, panels, Jinja templates and
components remain the implementations exercised by the tests. The YAML
parity suite likewise uses `tests/fixtures/yaml_parity/`, including a stable
EL7062 CSP fixture rather than the editable best-practice example.

## Dependencies

Python runs the basic checks without EPICS. For all checks, install EPICS Base
(`msi`, `softIoc`, and `libCom`) and Qt's `uic`. No EPICS source checkout,
ecmc build, EtherCAT master, or connected hardware is required.

With Conda (or equivalent Micromamba commands):

```sh
conda env create -f tests/environment.yml
conda activate ecmccfg-tests
```

Activation adds the EPICS tools to PATH. On Ubuntu, install Qt tools with:

```sh
sudo apt-get install qtbase5-dev-tools
export PATH="/usr/lib/qt5/bin:$PATH"
python3 tests/run_tests.py --verbose --strict
```

On other systems, put the installed Qt `uic` (or `uic-qt5`) on PATH. An existing
EPICS installation also works; the environment file is optional locally.
The tests support both Linux `libCom.so` and macOS `libCom.dylib`.

YAML comparison tests also require standalone ECB and the Python packages in
`environment.yml`. Build ECB with its standalone Makefile, then put `bin/ecb`
on PATH or set `ECB=/absolute/path/to/ecb`. CI pins ECB to commit
`79a9ef6c2c292efeb52adf7c45dbb30b114456b0` (1.6.0) and builds it with GCC;
this build does not require EPICS sources. On macOS, use `make -f Makefile LDLIBS=`
because Apple's standard library does not provide Linux's `libstdc++fs`.
ECB's Makefile calculates its build number from a local `main` branch. CI fetches
the history and names the pinned checkout `main` before compiling; without that
branch, ECB can build with an empty build number and abort when reading YAML.

Run only the generator comparisons with:

```sh
python3 -m unittest discover -s tests -p test_yaml_parity.py -v
```

The repository YAML smoke test renders the axis, encoder and PLC configurations
listed in `tests/fixtures/yaml_smoke.txt` through both loaders without starting an
IOC. Each loader must succeed, produce commands and emit no `ecmcExit` command.
The manifest lists examples that work with both loaders as checked in, without
IOC macro substitution or external PLC files. Add compatible examples to the
manifest as they are introduced. The focused parity tests also compare generated
commands for representative configurations.

Without `--strict`, checks with missing external tools are reported as skipped.
With `--strict`, any skip fails the run, so missing dependencies cannot silently
reduce CI coverage.

## GitHub Actions

`.github/workflows/hardware-free-tests.yml` runs on pushes, pull requests and
manual dispatch. It installs cached, prebuilt
[conda-forge EPICS Base packages](https://anaconda.org/conda-forge/epics-base)
using [setup-micromamba](https://github.com/mamba-org/setup-micromamba), installs
Qt tools, then runs the strict suite. Python and EPICS versions are specified
in `environment.yml`; transitive dependencies are resolved by Conda.

## Coverage and limits

- Optional PDO mappings and rejected option combinations for Ex72xx, Ex7411
  and Ex7062 hardware configurations.
- EPICS macro expansion, record names and references, scaling and setpoints.
- Database integrity across 31 configurations: unresolved macros, CALC/OCAL
  string limits and local record links (including shared master EcTool records).
- DS402 state decoding across all 65,536 statusword values using EPICS libCom.
- Database loading in softIoc, panel subscriptions and Qt UI compilation.
- Sequential slave loading: 98 combinations check that previous CSTCA/CSV
  configurations do not leak options into the next slave's defaults.
- Startup-validator regression cases.
- Slave identity startup gating and static firmware/revision/serial records,
  including older ECMC builds, simulation and disabled reads. The native
  generic SDO-string reader tests live in ECMC `tests/test_sdo_string.py`.
- ECB versus Python/Jinja command generation for physical CSV, PSI CSP,
  virtual axes, macros, monitoring, optional defaults, homing, axis PLC files and settings
  and additional encoder configuration. Both must reject missing required
  trajectory settings and invalid velocity types.

Generator comparisons preserve command order, macros and string values. They
ignore comments and line indentation and normalize complete numeric arguments
to configuration commands (for example `20` and `20.0`). They do not execute
the generated IOC-shell scripts or prove identical runtime axis state.
Unknown-key handling deliberately differs: Python purges unknown keys while
ECB rejects them. A separate test records that policy difference.
Another test records that ECB 1.6.0 includes PLC-file `#` comments in appended
PLC expressions while Python removes them. These are explicit compatibility
differences, not evidence of full loader equivalence.

The three fixtures in `fixtures/yaml_parity` are taken from the pinned ECB
repository's `scripts/yaml/{pax1,vax1,vax2}.yaml`. The CSP test reads the PSI
example directly, so edits to that example are also checked.

The configuration harness interprets the supported IOC-shell commands; it is
not a complete IOC-shell or ecmc implementation. Database checks do not start
hardware communication or prove real-time behavior.

## Suggested next tests

1. Run representative configurations through a real ecmc IOC in simulation
   mode to catch command syntax or API changes missed by the Python harness.
   This would be a separate integration job with prebuilt ecmc dependencies.
2. Generate representative axis configurations from the PSI YAML examples and
   validate the resulting startup scripts and databases end to end.
3. Check the installed configuration tree, including referenced scripts,
   templates and panels, to catch files omitted from packaging.
4. Compare selected PDO layouts against versioned vendor ESI fixtures to catch
   incorrect indices, sizes and channel offsets independently of the scripts.

## N6 and ecmccomp integration

N6 OPT PDO, database and panel checks are included in the normal suite.
The component checks use the actual sources in sibling `../ecmccomp` and
are run separately so an ecmccfg-only checkout needs no second repository:

```sh
python3 tests/integration/n6_position_output.py
python3 tests/integration/n6_pwm_output.py
```

Both repositories must contain the N6 PositionOutput/PWMOutput additions.
These checks cover all 49 position intervals on three outputs; PWM frequency
and duty bounds, generators and output routing; invalid options; per-master/
slave capabilities; startup order; shared-unit, generator, electrical and
output-ownership conflicts; cleanup and preservation of unrelated output bits. They capture SDO commands and
model bit writes; they do not operate a drive.

## Python simulation and slit checks

```sh
python3 tests/run_simulation_checks.py
python3 tests/integration/slit/run.py --case encoder_power
```

The first command runs isolated hardware-free checks from `tests/simulation/`.
The second prints the live test plan without connecting to EPICS. To run live
acceptance tests, start `tests/integration/slit/ioc/startup.cmd` from that IOC
directory and use `--prefix SIMSLIT: --run`. See
[integration/slit/README.md](integration/slit/README.md) and
[the Python simulator tools](../tools/simulation/README.md).
