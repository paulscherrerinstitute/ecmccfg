#==============================================================================
# general.cmd
#- Arguments: n/a
#-d /**
#-d   \brief Add general PVs
#-d   \details Script for adding general and master diagnostics EPICS PVs
#-d   \author Niko Kivel, Anders Sandstroem
#-d   \file
#-d   Macros (optional):
#-d     T_SMP_HOOK_MS  : Update rate of MCU-Updated PV [ms]
#-d     ECMC_PROC_HOOK : Same as PROC_HOOK
#-d     T_SMP_MS       : Maximum sample time of other records loaded by this script [ms]
#-d */

#- Add ecmc general records
#- Default EtherCAT panel rows: 1 for 0-10 slaves, 2 for 11-20, 3 above 20.
ecmcEpicsEnvSetCalc(ECMC_TEMP_EC_UI_ROWS,"1+(${ECMC_ECSLAVE_COUNT=0}>10)+(${ECMC_ECSLAVE_COUNT=0}>20)","%d")
#- Default axis panel rows: 1 for 0-10 axes, 2 for 11-20, 3 above 20.
ecmcEpicsEnvSetCalc(ECMC_TEMP_AX_UI_ROWS,"1+(${ECMC_AXIS_COUNT=0}>10)+(${ECMC_AXIS_COUNT=0}>20)","%d")
#- Thread timing uses RT logger by default; set THREAD_TIMING_RTLOG=0 for older ECMC or legacy raw asyn clients.
epicsEnvSet(ECMC_THREAD_TIMING_RTLOG,"${THREAD_TIMING_RTLOG=1}")
epicsEnvSet(ECMC_THREAD_TIMING_WINDOW_MS,"${THREAD_TIMING_WINDOW_MS=1000}")
ecmcEpicsEnvSetCalcTernary(ECMC_THREAD_TIMING_PORT,"${ECMC_THREAD_TIMING_RTLOG}=1","${ECMC_RTLOG_PORT=ecmcRTLog}","${ECMC_ASYN_PORT}")
ecmcEpicsEnvSetCalcTernary(ECMC_THREAD_TIMING_PREFIX,"${ECMC_THREAD_TIMING_RTLOG}=1","","T_SMP_MS=${T_SMP_MS=${ECMC_SAMPLE_RATE_MS}}/TYPE=asynInt32/")
ecmcEpicsEnvSetCalcTernary(ECMC_THREAD_TIMING_SUFFIX,"${ECMC_THREAD_TIMING_RTLOG}=1","","?")
ecmcFileExist("ecmcGeneral.db",1,1)
dbLoadRecords("ecmcGeneral.db","P=${ECMC_PREFIX},PORT=${ECMC_ASYN_PORT},ADDR=0,TIMEOUT=1,T_SMP_MS=${T_SMP_MS=${ECMC_SAMPLE_RATE_MS}},TSE=${ECMC_TSE},ECMC_PROC_HOOK=${ECMC_PROC_HOOK=''},T_SMP_HOOK_MS=${ECMC_T_SMP_HOOK_MS=${T_SMP_MS=${ECMC_SAMPLE_RATE_MS}}},EC_UI_ROWS=${ECMC_TEMP_EC_UI_ROWS},AX_UI_ROWS=${ECMC_TEMP_AX_UI_ROWS},THREAD_TIMING_PORT=${ECMC_THREAD_TIMING_PORT},THREAD_TIMING_PREFIX='${ECMC_THREAD_TIMING_PREFIX}',THREAD_TIMING_SUFFIX='${ECMC_THREAD_TIMING_SUFFIX}'")
epicsEnvUnset(ECMC_TEMP_EC_UI_ROWS)
epicsEnvUnset(ECMC_TEMP_AX_UI_ROWS)

#- Add realtime logger records
ecmcFileExist("ecmcRtLog.db",1,1)
dbLoadRecords("ecmcRtLog.db","P=${ECMC_PREFIX},PORT=${ECMC_RTLOG_PORT=ecmcRTLog},ADDR=0")

#- Add MCU sumamry records
ecmcFileExist("ecmcMcuInfoLast.db",1,1)
dbLoadRecords("ecmcMcuInfoLast.db","P=${ECMC_PREFIX},AXIS_COUNT=${ECMC_AXIS_COUNT=0},PLC_COUNT=${ECMC_PLC_COUNT=0},PLUGIN_COUNT=${ECMC_PLUGIN_COUNT=0},DS_COUNT=${ECMC_DS_COUNT=0},MOTION_SEQ_COUNT=${ECMC_MOTION_SEQ_COUNT=0},ECDOMAIN_COUNT=${ECMC_ECDOMAIN_COUNT=1},ECSLAVE_COUNT=${ECMC_ECSLAVE_COUNT=0}")
