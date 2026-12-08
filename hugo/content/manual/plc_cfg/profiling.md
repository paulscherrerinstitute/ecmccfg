---
title: PLC execution profiling
weight: 70
---

PLC execution profiling is disabled by default. Enable it for an individual PLC in the PLC panel or write 1 to `PLCxx-ProfileEnable`. The panel shows average and maximum times in microseconds, plus the scan count. Reset with `PLCxx-ProfileReset` before each test interval.

The read phase samples external variables; evaluation runs ExprTk; write includes local asyn refresh and global writes; snapshot is diagnostic capture. Total spans these four phases. Standalone PLC timing records are loaded by loadPLCFile.cmd. The profile data is published from the separate ecmcRTLog port, not the motion asyn port. Profiling adds clock reads and bookkeeping when enabled. Disable it after measurement. Disabled profiles retain the last published results. For older ECMC versions set PLC_PROFILE=0 when loading the PLC.

The measurements cover the PLC task, not the entire realtime cycle or subsequent centralized global asyn publication.
