---
title: Thread timing diagnostics
weight: 75
---

The eight existing MCU-ThdLat, MCU-ThdPrd, MCU-ThdExe and MCU-ThdSnd minimum/maximum PVs retain their names and nanosecond units. By default ECMCCFG routes these records to ecmcRTLog. The cyclic thread accumulates extrema and transfers one bounded snapshot per measurement window; the logger performs EPICS publication. No additional clock measurements are needed.

Set THREAD_TIMING_WINDOW_MS before loading general.cmd to configure the measurement window (default 1000 ms). The window is rounded up to a whole number of RT cycles and can extend if the logger has not consumed the preceding snapshot. Unlike the legacy per-record sampling intervals, all eight values share this window. Set THREAD_TIMING_RTLOG=0 for older ECMC or applications that require the legacy raw main-port timing parameters. The mode and window are read at entry into runtime; do not change the environment during runtime.

Motion PVs, thread status and the MCU-Updated processing hook remain on the main port. Timing publication is asynchronous and not suitable for motion synchronization.
