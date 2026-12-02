---
title: Thread timing diagnostics
weight: 75
---

The eight existing MCU-ThdLat, MCU-ThdPrd, MCU-ThdExe and MCU-ThdSnd minimum/maximum PVs retain their names and nanosecond units. ECMCCFG routes these records exclusively to ecmcRTLog. Matched ECMC and ECMCCFG versions are required. The cyclic thread accumulates extrema and transfers one bounded snapshot per measurement window; the logger performs EPICS publication. No additional clock measurements are needed.

Set THREAD_TIMING_WINDOW_MS before loading general.cmd to configure the measurement window (default 100 ms). The window is rounded up to a whole number of RT cycles and can extend if the logger has not consumed the preceding snapshot. Unlike the legacy per-record sampling intervals, all timing values share this window. Raw asyn clients must use ecmcRTLog instead of the old main port. The window is read at entry into runtime; do not change the environment during runtime.

Motion PVs, thread status and the MCU-Updated processing hook remain on the main port. Timing publication is asynchronous and not suitable for motion synchronization.

`MCU-ThdExeAvg` reports the arithmetic mean of completed cyclic execution times in nanoseconds over the same window as the execution extrema. The RT thread accumulates integer sum and count; division and EPICS publication take place in the non-RT logger. The first incomplete cycle is excluded. The execution trend in `ecmcMain.ui` includes min, max and average.

The optional callback-cycle comparison (load with `ECMC_THREAD_ASYN_PROFILE=1`) uses the same window: `MCU-ThdExeCbAvg`, `MCU-ThdExeCbMax`, `MCU-ThdExeCbCnt` describe complete RT cycles that executed the scheduled main asyn callback dispatch; `MCU-ThdExeNoCbAvg`, `MCU-ThdExeNoCbMax`, `MCU-ThdExeNoCbCnt` describe other cycles. Times are in ns; counts are in cycles. A zero count means that group's timing values are not meaningful (published as zero). This is a correlation with the scheduled dispatch, not an isolated callback duration. Array callbacks or parameter refreshes may also occur in other cycles. No extra clock reads or RT publication are used.

### Optional asyn workload profiling

Set `epicsEnvSet("ECMC_THREAD_ASYN_PROFILE","1")` before loading ECMCCFG and entering runtime (default disabled). This also loads `ecmcAsynProfile.db` containing 48 optional records: 42 asyn profiling records and six callback-cycle comparison records. These records are absent by default; the nine standard timing records remain available. `MCU-AsynProfile` indicates activation. `MCU-AsynDispatchAvg/Max/Cnt` report the scheduled main-port dispatch duration in ns and invocation count. `MCU-AsynScalarAvg/Max` count successful scalar submissions through ecmcAsynDataItem per RT cycle, including unchanged values (integer average rounded down). `MCU-AsynEmptyCnt/Avg/Max` and `MCU-AsynBusyCnt/Avg/Max` report the cycle count and whole-cycle execution time in ns for zero versus nonzero submissions. Zero counts indicate unavailable timing. These statistics use the existing timing mailbox/window. The profiler adds two clock reads per scheduled dispatch only when enabled, and a thread-local counter check on successful scalar submissions. It does not count all direct asyn writes or array callbacks; the hook and callback scheduling remain unchanged. All records use ecmcRTLog.

#### Scalar workload histogram

With the same opt-in profiler enabled, `MCU-AsynW{bucket}-{metric}` groups completed cycles by successful scalar refresh count: buckets `0to9`, `10to19`, `20to49`, `50to79`, `80plus`. Metrics are `Cnt` (cycles), `ExeAvg`/`ExeMax` (whole-cycle ns), `DispAvg`/`DispMax` (dispatch ns), and `DispCnt` (dispatch invocations). Dispatch averages use the dispatch count, not the cycle count; zero counts indicate unavailable timing. Statistics reset only after the existing mailbox accepts the snapshot. No extra clock measurements are added. All 30 records are on ecmcRTLog; the existing asyn scheduling remains unchanged.

### Scalar publication staggering

ECMC 11.2.3 enables workload-aware scalar publication staggering by default.
The startup planner distributes periodic axis and EtherCAT slave scalar
refreshes across RT cycles according to group sizes and sampling intervals.
No runtime scheduler is added. The configured `T_SMP_MS`, single-cycle
publication, waveform callbacks and scheduled main-port dispatch are unchanged.
Forced updates remain immediate and do not reset the seeded periodic counter.

No startup setting is required. To explicitly disable staggering, set
`epicsEnvSet("ECMC_ASYN_STAGGER","off")` before IOC initialization.
The values `balanced` and `legacy` select workload-aware and ID-based
axis/slave staggering respectively. The unified setting overrides the older
experimental switches `ECMC_ASYN_STAGGER_BALANCED`,
`ECMC_ASYN_STAGGER_SLAVES` and `ECMC_ASYN_STAGGER_AXES`. If the unified
setting is absent but any experimental switch is present, its old behavior
is retained. Remove all experimental switches to use the new default.
Profiling is independent and remains disabled unless explicitly enabled.
