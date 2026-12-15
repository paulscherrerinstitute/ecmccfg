+++
title = "Fast sampler"
weight = 21
chapter = false
+++

The fast sampler streams up to 32 scalar signals sampled synchronously in
the ECMC realtime cycle. Waveform publication runs on the independent
non-RT `ecmcSampler` port. Use matching ECMC and ECMCCFG versions.

## Setup

Use the fast sampler view in a compatible ecmc_cfg_tool, or the following
records (prepend your IOC prefix to `MCU-Sampler-`):

| Suffix | Purpose |
| --- | --- |
| Source1..32 | Source paths (CHAR waveforms); empty slots are unused |
| Divisor | Sample every N cycles, 1–65536 |
| PublishRate | Requested blocks/s, 1–100; default 20 |
| FrameMode | 0 = data waveforms; 1 = framed waveforms |
| Cmd | 1 = start, 0 = stop, 2 = release |
| State | 0 idle, 1 armed, 2 running, 3 complete, 4 stopped, 5 invalid |
| Rate / PublishRateAct | Actual sample / block rate in Hz |
| Samples / Count | Samples per block / latest block count (read-only) |
| Data1..32 / Frame1..32 | Latest waveform or framed waveform |
| Session / Sequence / FirstCycle / DroppedBlocks | Stream diagnostics |
| InvalidChannel | Rejected source or invalid binding index |

Configure while idle, start, monitor the selected waveform format, then stop.
Wait for terminal state and publisher completion before release or
reconfiguration; retry release if temporarily rejected. Only one client
should control a session.

Examples of sources: `ax6.enc.actpos`, `ax5.status.3`,
`plcs.plc1.static.value`, `ec0.s2.positionActual01`. Physical EtherCAT
scalar entries and supported axis/PLC scalars are accepted. Arrays,
simulated EtherCAT entries and externally written axis positions are not
supported. PLC samples repeat the stored value until its next update.

## Rates and synchronization

At 1 kHz with divisor 1 and publication at 20 Hz, each block contains
50 samples. The block length is rounded from sample rate / requested
publication rate and must be 1–4096. The service streams continuously;
finite capture is not selectable through the current asyn interface.

Frame mode prepends six values: session, sequence, first runtime-relative
cycle, sample rate, divisor and cumulative dropped-block count. Match session
and sequence across channels and check for gaps. Waveform callbacks are
paced, not atomic multi-channel delivery. Separate diagnostic PVs are polled
and need not correspond to a particular callback. Frame mode provides the
metadata with each block.

The sampler is distinct from terminal oversampling and the
[DAQ plugin]({{< relref "/manual/plugins/daq.md" >}}).
For implementation details see the
[ECMC sampler documentation](https://github.com/anderssandstrom/ecmc/blob/v11.2.4_RC1/docs/fast-sampler.md).
