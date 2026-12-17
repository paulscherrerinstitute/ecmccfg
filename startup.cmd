#==============================================================================
# startup.cmd
#-------------- Information:
#- Description: ecmccfg startup.script
#-
#- by Niko Kivel, Paul Scherrer Institute, 2018
#- email: niko.kivel@psi.ch
#- and Anders Sandström, ESS, 2020
#- email: anders.sandstroem@psi.ch
#-
#-###############################################################################
#-
#- Arguments
#- [mandatory]
#- SYS
#-
#- [optional]
#- ECMC_VER          = 11.2.4
#- EthercatMC_VER    = 3.0.2 (obsolete)
#- INIT              = initAll
#- MASTER_ID         = 0 <-- put negatuve number to disable master, aka non ec-mode
#- SIM               = 0. Set to 1 to use memory simulation for MASTER_ID >= 0
#- SCRIPTEXEC        = iocshLoad
#- NAMING            = mXsXXX (default), ClassicNaming, ESSnaming
#- EC_RATE           = 1000
#- MODE              = FULL / DAQ
#-    FULL:  Init ecmc with support for both motion and DAQ (DEFAULT)
#-    DAQ:   Init ecmc with support for only daq (not motion)
#-    NO_MR: Init ecmc with support for motion (without motor record) and DAQ
#- PVA               = YES / NO
#- TMP_DIR           = directory for temporary files
#- ENG_MODE          = 1/0. If ENG_MODE is set then PVs used for commissioning will be avaialble
#- PLC_WRITE         = 0/1. Explicitly allow one-shot online PLC scalar writes (default 0).
#- BEC_MODE          = 1/0. If BEC_MODE is set the all PVs will be throttled to a maximum of 10Hz  
#- EC_TOOL_PATH      = Path to ethercat tool defaults to ethercat tool in ECmasterECMC_DIR, 
#- otherwise            "/opt/etherlab/bin/ethercat"
#- MX_1..MX_5        = Optional MB1120 slave positions for chained MX-System
#-                     baseplates, processed in order before addMaster.cmd
#- MX_REPORT         = Print slaves before and after each MX rescan (default 0)
#- MX_RESCAN_DELAY   = Delay before each MX rescan in seconds (default 3)
#- ASYN_STAGGER      = Scalar publication staggering: off (default), balanced, or id-based (legacy alias)
#- MAX_PARAM_COUNT   = Maximum asyn param count, defaults to 1675
#- PNL_COLOR_ID      = Panel color ID, defaults to 0
#- ECMC_REQUIRE_ECMC = Command used to load ecmc. Defaults to "require ecmc".
#-                    Set to "#-" when ecmc is already registered by a classic IOC.
#- ECMC_STARTUP_GATE = 1/0, default 0 (legacy startup). Set to 1 to hold
#-                     axes/PLCs until IOC readiness and bus stabilization.
#- START_EPICS_FIRST  = 1/0, default 0 (ecmc starts first). Set to 1 to let
#-                      EPICS initialization/autosave restore run before ECMC
#-                      runtime and EtherCAT are started asynchronously.
#- EC_TIMEOUT         = Timeout in seconds for EtherCAT bus (default 45s) 
#-
#- [set by module]
#- ECMC_CONFIG_ROOT       = root directory of ${MODULE}
#- ECMC_CONFIG_DB         = database directory of ${MODULE}
#- EthercatMC_DB          = database directory of EthercatMC
#- ECMC_EC_MASTER_ID      = EtherCAT master id in use (for use in later scripts)
#- ECMC_EC_SAMPLE_RATE    = EtherCAT bus sampling rate [Hz] (1000 default)
#- ECMC_EC_SAMPLE_RATE_MS = EtherCAT bus sampling rate [ms] (1 default)
#- ECMC_MODE              = ecmc mode. FULL/DAQ, Defaults to FULL
#- ECMC_PVA               = use pva, default NO
#- ECMC_SUPPORT_MOTION    = Variable to be used to block use of motion (""/empty=support motion or "#-"=disable motion)
#- ECMC_TMP_DIR           = directory for temporary files, defaults to "/tmp/${IOC}/EcMaster_${ECMC_EC_MASTER_ID}}/"
#- ECMC_EC_TOOL_PATH      = path to ethercat tool
#- ECMC_SAMPLE_RATE_MS    = current record update rate in milli seconds
#- ECMC_SAMPLE_RATE_MS_ORIGINAL = ECMC_SAMPLE_RATE_MS (used for restore to default if ECMC_SAMPLE_RATE_MS is changed)
#- ECMC_BEC_MODE          = Limit PV update rate to 10Hz if in BEC_MODE
#- ECMC_START_EPICS_FIRST = Bit stating in which sequence epics is started (before or after ecmc)
#-
#-------------------------------------------------------------------------------
#- Halt on error (dbLoad*)
on error halt
#-
#-------------------------------------------------------------------------------
#- load required modules
epicsEnvSet(ECMC_VER,${ECMC_VER=11.2.4})
epicsEnvSet("ECMC_REQUIRE_ECMC", "${ECMC_REQUIRE_ECMC=require ecmc}")
${ECMC_REQUIRE_ECMC} "${ECMC_VER}"
ecmcLogBufferWrite("INFO","IOC startup started.")

#- Require EthercatMC if used.
ecmcEpicsEnvSetCalcTernary(ECMC_EXE_CMD, "'${ECMC_MR_MODULE=ecmcMotorRecord}'='EthercatMC'", "require  EthercatMC ${EthercatMC_VER=3.0.2} # Using EthercatMC motor record support.","# Using ecmcMotorRecord motor record support.")
${ECMC_EXE_CMD}
epicsEnvUnset(ECMC_EXE_CMD)
#-
#-------------------------------------------------------------------------------
#- define default PATH for scripts and database/templates
epicsEnvSet("ECMC_CONFIG_ROOT",     "${ecmccfg_DIR}")
epicsEnvSet("ECMC_CONFIG_DB",       "${ecmccfg_DB}")
#- define command for script execution, PSI: <3.15 runScript(), else like for ESS: iocshLoad()
epicsEnvSet("SCRIPTEXEC",           "${SCRIPTEXEC=iocshLoad}")
#-
#-------------------------------------------------------------------------------
#- define IOC Prefix
epicsEnvSet("SM_PREFIX",            "${IOC}:")    # colon added since IOC is _not_ PREFIX

#-
#-------------------------------------------------------------------------------
#- define the link to a PV that should be foward-linked after EC-frame is processes
#- This is for deterministic processing of data _after_ ECMC is done
epicsEnvSet("ECMC_PROC_HOOK",       "${PROC_HOOK=''}")
#-

#- Set BEC_MODE for use in later scripts
epicsEnvSet(ECMC_BEC_MODE,${BEC_MODE=0})

#-------------------------------------------------------------------------------
#- Set max asyn param count ECMC_ASYN_PORT_MAX_PARAMS can override
epicsEnvSet("ECMC_ASYN_PORT_MAX_PARAMS",${ECMC_ASYN_PORT_MAX_PARAMS=${MAX_PARAM_COUNT=1675}})

#-------------------------------------------------------------------------------
#- Default scalar publication staggering to off before loading the init script.
epicsEnvSet("ECMC_ASYN_STAGGER", "${ASYN_STAGGER=${ECMC_ASYN_STAGGER=off}}")

#-------------------------------------------------------------------------------
#- call init-script, defaults to 'initAll'

epicsEnvSet(ECMC_MODE, ${MODE=FULL})
ecmcEpicsEnvSetCalcTernary(ECMC_SUPPORT_MOTION, "'${ECMC_MODE=FULL}'!='DAQ'","","# MODE == DAQ, DISABLING MOTION.")
epicsEnvShow(ECMC_SUPPORT_MOTION)
ecmcEpicsEnvSetCalcTernary(ECMC_USE_MOTOR_RECORD, "'${ECMC_MODE=FULL}'=='FULL'","","# MODE != FULL, DISABLING MOTOR RECORD.")
epicsEnvShow(ECMC_USE_MOTOR_RECORD)
ecmcFileExist("${ECMC_CONFIG_ROOT}${INIT=initAll}.cmd",1)
${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}${INIT=initAll}.cmd"

#-
#-------------------------------------------------------------------------------
# suffix for pva enabled scripts, templates and substitutions
ecmcEpicsEnvSetCalcTernary(ECMC_PVA, "${PVA=0}", "Pva","")

#-
#-------------------------------------------------------------------------------
# Set EtherCAT frequency (defaults to 1000)
ecmcConfigOrDie "Cfg.SetSampleRate(${EC_RATE=1000})"

#-
#- Set current EtherCAT sample rate
#- Note: Not the same as ECMC_SAMPLE_RATE_MS which is for record update
epicsEnvSet("ECMC_EC_SAMPLE_RATE" ,   ${EC_RATE=1000})
ecmcEpicsEnvSetCalc("ECMC_EC_SAMPLE_RATE_MS" ,1000/${ECMC_EC_SAMPLE_RATE=1000})

# Update records in 10ms (100Hz) for FULL MODE and in EC_RATE for DAQ mode
ecmcEpicsEnvSetCalcTernary(ECMC_SAMPLE_RATE_MS, "'${ECMC_MODE=FULL}'=='DAQ'","${ECMC_EC_SAMPLE_RATE_MS}","10")

#- BEC_MODE: Throttle PV updates to 10Hz
ecmcEpicsEnvSetCalcTernary(BEC_MODE_EXE, "${ECMC_BEC_MODE=0}=1","","#-")
${BEC_MODE_EXE=#}${SCRIPTEXEC} ${ECMC_CONFIG_ROOT}setRecordUpdateRate.cmd "RATE_MS=100"  # Throttling update rate to 10Hz
epicsEnvSet(ECMC_SAMPLE_RATE_MS_ORIGINAL,${ECMC_SAMPLE_RATE_MS})

#-
#-------------------------------------------------------------------------------
#- define naming convention script
epicsEnvSet("ECMC_P_SCRIPT",        "${NAMING=mXsXXX}")

#- Set path to ethercat tool before MX-System discovery and addMaster.cmd.
epicsEnvSet(ECMC_EC_TOOL_PATH,${EC_TOOL_PATH="/opt/etherlab/bin/ethercat"})
ecmcEpicsEnvSetCalcTernary(ECMC_USE_ECmasterECMC_DIR, "'${ECmasterECMC_DIR='empty'}'=='empty'", "#-","")
${ECMC_USE_ECmasterECMC_DIR}epicsEnvSet(ECMC_EC_TOOL_PATH, "${ECmasterECMC_DIR}bin/${EPICS_HOST_ARCH}/ethercat")
epicsEnvUnset(ECMC_USE_ECmasterECMC_DIR)

#- Domain failure counters are diagnostic only; simulation retains its main-port records.
#- Set before claiming the master, which creates domain zero.
ecmcEpicsEnvSetCalcTernary(ECMC_EC_DOMAIN_FAIL_RTLOG,"${SIM=0}=0 and ${ECMC_EC_DOMAIN_FAIL_RTLOG=1}=1",1,0)

#- Persist SIM for the common runtime-start record loader.
epicsEnvSet("ECMC_SIM", "${SIM=0}")

#- Select memory simulation before any master is claimed. SIM=0 retains the
#- default EtherCAT backend without requiring simulation commands in older ECMC.
ecmcEpicsEnvSetCalcTernary(ECMC_SIM_CMD, "${SIM=0}=1 and ${MASTER_ID=0}>=0", "", "#-")
${ECMC_SIM_CMD}ecmcConfigOrDie "Cfg.SetIoBackend(${MASTER_ID=0},1)"
epicsEnvUnset(ECMC_SIM_CMD)

#- Open downstream MX-System baseplates in discovery order. MX_1..MX_5 contain
#- the MB1120 slave positions; an empty macro skips that position.
ecmcEpicsEnvSetCalcTernary(ECMC_MX_1_CMD, "'${MX_1=}'!='' and ${MASTER_ID=0}>=0 and ${SIM=0}=0", "", "#-")
ecmcEpicsEnvSetCalcTernary(ECMC_MX_2_CMD, "'${MX_2=}'!='' and ${MASTER_ID=0}>=0 and ${SIM=0}=0", "", "#-")
ecmcEpicsEnvSetCalcTernary(ECMC_MX_3_CMD, "'${MX_3=}'!='' and ${MASTER_ID=0}>=0 and ${SIM=0}=0", "", "#-")
ecmcEpicsEnvSetCalcTernary(ECMC_MX_4_CMD, "'${MX_4=}'!='' and ${MASTER_ID=0}>=0 and ${SIM=0}=0", "", "#-")
ecmcEpicsEnvSetCalcTernary(ECMC_MX_5_CMD, "'${MX_5=}'!='' and ${MASTER_ID=0}>=0 and ${SIM=0}=0", "", "#-")
${ECMC_MX_1_CMD}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}mxEnableDownStreamBaseplate.cmd", "MASTER_ID=${MASTER_ID=0},MB1120_SID=${MX_1=0},REPORT=${MX_REPORT=0},RESCAN_DELAY=${MX_RESCAN_DELAY=3}"
${ECMC_MX_2_CMD}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}mxEnableDownStreamBaseplate.cmd", "MASTER_ID=${MASTER_ID=0},MB1120_SID=${MX_2=0},REPORT=${MX_REPORT=0},RESCAN_DELAY=${MX_RESCAN_DELAY=3}"
${ECMC_MX_3_CMD}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}mxEnableDownStreamBaseplate.cmd", "MASTER_ID=${MASTER_ID=0},MB1120_SID=${MX_3=0},REPORT=${MX_REPORT=0},RESCAN_DELAY=${MX_RESCAN_DELAY=3}"
${ECMC_MX_4_CMD}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}mxEnableDownStreamBaseplate.cmd", "MASTER_ID=${MASTER_ID=0},MB1120_SID=${MX_4=0},REPORT=${MX_REPORT=0},RESCAN_DELAY=${MX_RESCAN_DELAY=3}"
${ECMC_MX_5_CMD}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}mxEnableDownStreamBaseplate.cmd", "MASTER_ID=${MASTER_ID=0},MB1120_SID=${MX_5=0},REPORT=${MX_REPORT=0},RESCAN_DELAY=${MX_RESCAN_DELAY=3}"
epicsEnvUnset(ECMC_MX_1_CMD)
epicsEnvUnset(ECMC_MX_2_CMD)
epicsEnvUnset(ECMC_MX_3_CMD)
epicsEnvUnset(ECMC_MX_4_CMD)
epicsEnvUnset(ECMC_MX_5_CMD)

#- add master (defaults to '0'), no master when MASTER_ID < 0
ecmcEpicsEnvSetCalcTernary(ECMC_MASTER_CMD, "${MASTER_ID=0}>=0", "","#- ")
${ECMC_MASTER_CMD} ecmcFileExist("${ECMC_CONFIG_ROOT}addMaster.cmd",1)
${ECMC_MASTER_CMD} ${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}addMaster.cmd", "MASTER_ID=${MASTER_ID=0}"
epicsEnvSet("ECMC_EC_MASTER_ID" ,${MASTER_ID=0})

#- Commissioning? load commissioning extra records for example controller pid params
ecmcEpicsEnvSetCalcTernary(ECMC_ENG_MODE_CMD, "${ENG_MODE=0}>0", "","#- ")
epicsEnvShow(ECMC_ENG_MODE_CMD)
epicsEnvSet(ECMC_ENG_MODE,${ENG_MODE=0})
epicsEnvSet(ECMC_PLC_WRITE,${PLC_WRITE=0})
#- Load safety profiling records automatically when supported; 0 opts out.
epicsEnvSet(ECMC_SAFETY_PROFILE,${SAFETY_PROFILE=1})

#-------------------------------------------------------------------------------
#- temp dir for file output
epicsEnvSet("ECMC_TMP_DIR",         "${TMP_DIR=/tmp/${IOC}/EcMaster_${ECMC_EC_MASTER_ID}}/")
system "mkdir -p ${ECMC_TMP_DIR}"

#-------------------------------------------------------------------------------
#- temp dir for file output
epicsEnvSet("ECMC_TMP_DIR",         "${TMP_DIR=/tmp/${IOC}/EcMaster_${ECMC_EC_MASTER_ID}}/")
system "mkdir -p ${ECMC_TMP_DIR}"

#-------------------------------------------------------------------------------
#- Set default diag params
ecmcFileExist("${ECMC_CONFIG_ROOT}setDiagnostics.cmd",1)
${SCRIPTEXEC} ${ECMC_CONFIG_ROOT}setDiagnostics.cmd

#- Load ecmc information into record
dbLoadRecords("ecmcMcuInfo.db","P=${SM_PREFIX},ECMC_VER=${ECMC_VER}, M_ID=${ECMC_EC_MASTER_ID}, ,MCU_NAME=${ECMC_P_SCRIPT}, HOSTNAME=${HOSTNAME=${IOC}}, M_RATE=${ECMC_EC_SAMPLE_RATE}, M_TIME=${ECMC_EC_SAMPLE_RATE_MS},PV_TIME=${ECMC_SAMPLE_RATE_MS}, MCU_MODE=${ECMC_MODE},MCU_SIM=${ECMC_SIM=0},MCU_PVA=${PVA=No},MCU_ENG=${ECMC_ENG_MODE=0},PNL_COLOR_ID=${PNL_COLOR_ID=0}")

#-------------------------------------------------------------------------------
#- Optional sampler: detect the registered independent asyn port.
${ECMC_FAST_SAMPLER_LOAD=#-}dbLoadRecords("ecmcFastSampler.db","P=${SM_PREFIX}")

#- Initialize links to first objects to -1
ecmcFileExist(ecmcAxFirstAxis.db,1,1)
dbLoadRecords(ecmcAxFirstAxis.db,"P=${ECMC_PREFIX}")

ecmcFileExist(ecmcEcFirstSlave.db,1,1)
dbLoadRecords(ecmcEcFirstSlave.db,"P=${ECMC_PREFIX}")

ecmcFileExist(ecmcPlcFirstPlc.db,1,1)
dbLoadRecords(ecmcPlcFirstPlc.db,"P=${ECMC_PREFIX}")

ecmcFileExist(ecmcPlgFirstPlg.db,1,1)
dbLoadRecords(ecmcPlgFirstPlg.db,"P=${ECMC_PREFIX}")

ecmcFileExist(ecmcDsFirstDs.db,1,1)
dbLoadRecords(ecmcDsFirstDs.db,"P=${ECMC_PREFIX}")

#-
#- Ensure that this command is not executed twice (ESS vs PSI)
epicsEnvSet("ECMCCFG_INIT" ,"#")

#- Ensure start of app thread and apply cfg (ESS maybe don't have the atInit command)
on error continue
ecmcFileExist("${ECMC_CONFIG_ROOT}finalize.cmd",1)

epicsEnvSet(ECMC_START_EPICS_FIRST, ${START_EPICS_FIRST=0})
ecmcEpicsEnvSetCalcTernary(ECMC_START_EPICS_FIRST_CMD,"${ECMC_START_EPICS_FIRST}=1",'','#-')
ecmcEpicsEnvSetCalcTernary(ECMC_START_ECMC_FIRST_CMD,"${ECMC_START_EPICS_FIRST}=0",'','#-')
atInit "$(SCRIPTEXEC) ($(ECMC_CONFIG_ROOT)finalize.cmd)"

#- Set default EtherCAT startup timeout
ecmcConfigOrDie "Cfg.SetEcStartupTimeout(${EC_TIMEOUT=45})"

on error halt
