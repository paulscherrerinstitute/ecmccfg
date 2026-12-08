+++
title = "Online PLC variable writes"
weight = 18
chapter = false
+++

## Purpose

One-shot online writes allow a commissioning client to change an existing
registered PLC scalar without creating a dedicated EPICS record for it.
The feature is disabled by default and must be explicitly enabled for the IOC.

{{% notice warning %}}
Changing a PLC variable can affect motion, interlocks and equipment behavior.
Only write variables whose meaning and consequences are understood. The
permission flag is not a safety function or a replacement for EPICS access
security or hardware interlocks.
{{% /notice %}}

## Enable at startup

```iocsh
require ecmccfg "PLC_WRITE=1"
```

| Startup argument | Behavior |
| --- | --- |
| `PLC_WRITE=0` (default) | Do not enable one-shot online PLC writes. |
| `PLC_WRITE=1` | Explicitly allow one-shot online PLC writes when the runtime mailbox opens. |

The startup script stores this argument in `ECMC_PLC_WRITE`.
Before entering runtime, `setAppMode.cmd` calls
`Cfg.SetOnlinePlcWrites(1)` when the argument is 1. This option is independent
of `ENG_MODE`.

The underlying configuration command accepts 0 or 1, and only works when
both the requested and actual ECMC application modes are CONFIG.
It cannot be used to enable online writes remotely in runtime mode.
For normal IOC operation, change the startup argument and restart the IOC
to change this permission.

## Read back the actual permission

The IOC-wide binary input record is:

```text
$(IOC):MCU-PlcWriteEna-RB
```

For example:

```bash
caget SIMSLIT:MCU-PlcWriteEna-RB
```

| Value | Meaning |
| --- | --- |
| 0 (Disabled) | The online write mailbox is closed. |
| 1 (Enabled) | The mailbox is open for eligible one-shot write requests. |

The record uses the read-only `RTLOG_PLC_WRITE_ENABLED` Int32 parameter at
address 0 on the `ecmcRTLog` asyn port. It reflects the runtime mailbox
admission state, not simply the configured startup flag. It is disabled
before runtime and after the runtime mailbox closes. Status changes are
published by the RT logger outside the cyclic motion thread.

Enabled does not guarantee that an individual write is valid or that the
mailbox is free. The IOC validates each request separately.

## Use ecmc_cfg_tool

Open the PLC's **Compiled source / variables** browser and load the compiled
source. The browser displays the IOC write permission as enabled, disabled,
or unknown. Unknown means the readback is unavailable, for example with an
older IOC or a disconnected PV.

Right-click an eligible registered variable in the source or watch list,
select **Write value once…**, enter a finite numeric value, and confirm
the operation. The global GUI write protection must also allow writes.
If the IOC explicitly reports Disabled, the write action is unavailable.
An unknown readback preserves compatibility with older IOCs; it does not
override server-side validation.

The online write applies once. PLC logic can overwrite the new value
immediately afterwards. Refresh the variable snapshot to inspect the
current value. Do not confuse successful write acknowledgement with a
persistent value change.

## Command interface

For clients implementing the command protocol, use the following commands:

| Command | Purpose |
| --- | --- |
| `GetPLCWriteToken()` | Read the last accepted IOC-wide request token. |
| `WritePLCVarOnce(<plcIndex>,<name>,<value>,<token>)` | Submit one scalar write. An OK response means accepted, not applied. |
| `GetPLCWriteStatus(<token>)` | Read the state of that request. |

Use a positive signed 32-bit token greater than the last accepted token.
The command name is the registered variable name, such as
`static.counter` or `global.mode`, not an EPICS PV name or the
`plcs.plcN.` asyn path. The selected PLC must exist and be compiled, and
the variable must resolve to an eligible writable scalar binding.
The PLC browser exposes registered static and global scalars for this operation,
not expression-local `var` declarations or arbitrary axis/EtherCAT variables.

For example, assuming PLC 3 contains `static.counter` and the last accepted
token is 7, the protocol is:

```text
GetPLCWriteToken()
WritePLCVarOnce(3,static.counter,10,8)
GetPLCWriteStatus(8)
```

| Request status | Meaning |
| --- | --- |
| 0 | Idle, unknown or replaced token. |
| 1 | Pending. |
| 2 | Applying. |
| 3 | Applied in the realtime thread. |
| 4 | Cancelled. |

Only one write can be pending or applying at a time per IOC. The runtime
thread consumes the accepted request at a cycle boundary. Serialize command
transactions, wait for acknowledgement, and never automatically repeat an
uncertain motion-related write. If a timeout or communication failure occurs,
verify the current variable and machine state before attempting another write.

The PLC browser uses the long command interface through
`ecmc_command_client`, including the dedicated BOUT submission path, so
long variable names and numeric values need not fit the short command string.

## Existing PLC variable PVs

The startup option gates the one-shot command mailbox only. It does not
disable PLC execution, ordinary reads, or existing EPICS records explicitly
linked to PLC variables through `addPlcVarAnalog.cmd`,
`addPlcVarBinary.cmd` or custom asyn records. Those remain the preferred
interface for routine operation and automation.

See [PLC best practice]({{< relref "/manual/plc_cfg/best_practice.md" >}})
for configuring permanent PVs and
[Startup and IOC configuration]({{< relref "/manual/general_cfg/startup/_index.md" >}})
for startup options.
