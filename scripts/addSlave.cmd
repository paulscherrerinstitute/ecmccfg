#==============================================================================
# addSlave.cmd
#- Arguments: HW_DESC, [SLAVE_ID = 0, SUBST_FILE, P_SCRIPT, NELM, DEFAULT_SUBS, DEFAULT_SLAVE_PVS, MACROS, OPT]

#-d /**
#-d   \brief Script for adding a slave to the EtherCAT bus configuration.
#-d   \details Adds the respective hardware to the bus configuration, adds specific and default PV to the EPICS database. For some/most slaves also a default
#-d   \author Niko Kivel
#-d   \file
#-d   \param HW_DESC Hardware descriptor, i.e. EL1008
#-d   \param SLAVE_ID (optional) bus position
#-d   \param ASYN_GROUP (optional) publication group ID, default -1 (independent balancing)
#-d   \param SUBST_FILE (optional) substitution file
#-d   \param P_SCRIPT (optional) naming convention prefix script
#-d   \param NELM (optional) Used for oversampling cards. Defaults to 1
#-d   \param DEFAULT_SUBS (optional) option to disable default PVs for mapped PDOs
#-d   \param DEFAULT_SLAVE_PVS (optional, caution!) basic slave PVs, i.e. ${ECMC_P}-Operational will be suppressed
#-d   \param READ_IDENTITY (optional) Read static firmware/revision/serial metadata at startup, default ECMC_READ_SLAVE_IDENTITY=1
#-d   \param OPT (optional) option macros passed only to the hardware snippet
#-d   \param CALLED_FROM_CFG_SLAVE (optional) Set if called by configureSlave.cmd, default 0
#-d   \param MACROS: MACROS for subst file
#-d   \note Example calls:
#-d   \note - call w/o SLAVE_ID
#-d   \code
#-d     ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd, "HW_DESC=EL7037"
#-d   \endcode
#-d   \note - call w/ SLAVE_ID
#-d   \code
#-d     ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd, "HW_DESC=EL1018, SLAVE_ID=1"
#-d   \endcode
#-d   \note - call w/ SLAVE_ID and P_SCRIPT
#-d   \code
#-d     ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd, "HW_DESC=EL1018, SLAVE_ID=1, P_SCRIPT=mXsXXX"
#-d   \endcode
#-d   \note - call w/ default PDO PVs disabled
#-d   \code
#-d     ${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd, "HW_DESC=EL3204, DEFAULT_SUBS=false, DEFAULT_SLAVE_PVS=true"
#-d   \endcode
#-d   \pre A master has to be claimed by calling \b addMaster.cmd, which is typically done within the startup.script
#-d   \post After all slaves have been added to the bus configuration, \b applyConfig.cmd has to be called.
#-d */

#- Only allow macro CONFIG if called from configureSlave.cmd  (avoid copy paste errors)
ecmcEpicsEnvSetCalcTernary(ECMC_ADD_SLAVE_INVALID_CONFIG,"'${CONFIG=NAN}'!='NAN' and ${CALLED_FROM_CFG_SLAVE=0}!=1","","#-")
${ECMC_ADD_SLAVE_INVALID_CONFIG}ecmcExit : Error: addSlave.script is not accepting CONFIG macro. Use configureSlave.cmd instead
epicsEnvUnset(ECMC_ADD_SLAVE_INVALID_CONFIG)

#-Clear panel data (ensure new)
epicsEnvUnset(ECMC_HW_PANEL)
epicsEnvSet(ECMC_HW_OPTIONS, "")

epicsEnvSet("ECMC_EC_SLAVE_NUM",  "${SLAVE_ID=0}")
epicsEnvSet("HW_DESC",            "${HW_DESC}")
epicsEnvSet("P_SCRIPT",           "${P_SCRIPT=${ECMC_P_SCRIPT}}")

#- Define the slave prefix before the hardware script. This allows configurable
#- hardware scripts to load feature-specific records directly. HW_DESC is used
#- as the preliminary hardware type; the naming script is run again below with
#- the hardware script's ECMC_EC_HWTYPE to preserve existing behaviour.
ecmcFileExist("${ECMC_CONFIG_ROOT}ecmc${P_SCRIPT}.cmd",1)
${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}ecmc${P_SCRIPT}.cmd" "MASTER_ID=${ECMC_EC_MASTER_ID},SLAVE_POS=${ECMC_EC_SLAVE_NUM},HWTYPE=${HW_DESC}"

#- clear previous component type (ensure correct ECMC_EC_COMP_TYPE is set for the slave)
epicsEnvUnset(ECMC_EC_COMP_TYPE)

#- add ${HW_DESC} to the bus at position ${SLAVE_ID}
ecmcFileExist("${ECMC_CONFIG_ROOT}ecmc${HW_DESC}.cmd",1)
${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}ecmc${HW_DESC}.cmd" "NELM=${NELM=1},${OPT=}"

#- Register the component type selected by the hardware script for axis
#- hardware profiles. Fall back to HW_DESC if the script did not set one.
#- ECMC_EC_COMP_TYPE was cleared just before executing the hardware script,
#- so a value from a previous slave cannot leak into this registration.
epicsEnvSet("ECMC_HW_M${ECMC_EC_MASTER_ID}_S${ECMC_EC_SLAVE_NUM}", "${ECMC_EC_COMP_TYPE=${HW_DESC}}")
#- Preserve the actual hardware script variant too: component types can be
#- shared between CSV/CSP/OPT mappings with different PDO layouts.
epicsEnvSet("ECMC_HW_SCRIPT_M${ECMC_EC_MASTER_ID}_S${ECMC_EC_SLAVE_NUM}", "${HW_DESC}")

epicsEnvSet(ECMC_ASYN_GROUP_EC${ECMC_EC_MASTER_ID}_S${ECMC_EC_SLAVE_NUM},${ASYN_GROUP=-1})

#- deduce what the prefix should be
ecmcFileExist("${ECMC_CONFIG_ROOT}ecmc${P_SCRIPT}.cmd",1)
${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}ecmc${P_SCRIPT}.cmd" "MASTER_ID=${ECMC_EC_MASTER_ID},SLAVE_POS=${ECMC_EC_SLAVE_NUM},HWTYPE=${ECMC_EC_HWTYPE}"
epicsEnvSet("ECMC_S${ECMC_EC_SLAVE_NUM}_PREFIX", "${ECMC_P}")
dbLoadRecords("ecmcAsynGroup.db","P=${ECMC_P},ASYN_GROUP=${ASYN_GROUP=-1}")

ecmcEpicsEnvSetCalcTernary(DEFAULT_SUBS, "${DEFAULT_SUBS=True}", "","#- ")
${DEFAULT_SUBS}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}applySubstitutions.cmd" "SUBST_FILE=ecmc${ECMC_SUBST_TYPE=${ECMC_EC_HWTYPE}}.substitutions,ECMC_P=${ECMC_P},MACROS='${MACROS=}'"
epicsEnvUnset(DEFAULT_SUBS)
epicsEnvUnset(ECMC_SUBST_TYPE)

#- Read startup metadata and load the standard slave records.
ecmcEpicsEnvSetCalcTernary(DEFAULT_SLAVE_PVS, "${DEFAULT_SLAVE_PVS=True}", "","#- ")
${DEFAULT_SLAVE_PVS}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}slaveIdentity.cmd" "READ_IDENTITY=${READ_IDENTITY=${ECMC_READ_SLAVE_IDENTITY=1}}"
${DEFAULT_SLAVE_PVS}${SCRIPTEXEC} "${ECMC_CONFIG_ROOT}applySubstitutions.cmd" "SUBST_FILE=ecmcEcTiming.substitutions,ECMC_P=${ECMC_P}"
#- Expose existing discovery metadata under the simulation prefix.
ecmcEpicsEnvSetCalcTernary(ECMC_SIM_META_CMD, "${ECMC_SIM=0}=1", "", "#-")
${ECMC_SIM_META_CMD}${DEFAULT_SLAVE_PVS}dbLoadRecords("ecmcSimulationSlaveAliases.db","SOURCE_P=${ECMC_P},SIM_P=${ECMC_SIM_PREFIX=${ECMC_PREFIX}SIM:},MASTER_ID=${ECMC_EC_MASTER_ID},SLAVE_POS=${ECMC_EC_SLAVE_NUM}")
epicsEnvUnset(ECMC_SIM_META_CMD)
epicsEnvUnset(DEFAULT_SLAVE_PVS)
epicsEnvUnset(ECMC_HW_OPTIONS)

#- Do not set NxtSlv "pointer" if this is the first slave (ECMC_EC_PREVIOUS_SLAVE==-1)
ecmcEpicsEnvSetCalcTernary(ECMC_EXE_NEXT_SLV,"${ECMC_EC_PREV_SLAVE_NUM=-1}>=0", "","#- ")
#- Next slave of the previous slave is this slave
${ECMC_EXE_NEXT_SLV}dbLoadRecords(ecmcEcPrevSlave.db,"NEXT_SLAVE_ID=${ECMC_EC_SLAVE_NUM=-1},PREV_ECMC_P=${ECMC_PREV_ECMC_P=""}")
epicsEnvUnset(ECMC_EXE_NEXT_SLV)

#- If this is the first added slave then store value in P:MCU-Cfg-EC-FrstObjId
ecmcEpicsEnvSetCalcTernary(ECMC_EXE_FIRST_SLAVE,"${ECMC_EC_PREV_SLAVE_NUM=-1}<0", "","#- ")
#- Next slave of the previous slave is this slave
${ECMC_EXE_FIRST_SLAVE}dbLoadRecords(ecmcEcFirstSlave.db,"P=${ECMC_PREFIX},FIRST_SLAVE_ID=${ECMC_EC_SLAVE_NUM}")
epicsEnvUnset(ECMC_EXE_FIRST_SLAVE)

#- Store info to populate the ECMC_P-NxtSlv "pointer" of next added slave
epicsEnvSet(ECMC_PREV_ECMC_P,${ECMC_P})
epicsEnvSet(ECMC_EC_PREV_SLAVE_NUM,${ECMC_EC_SLAVE_NUM})

# increment SLAVE_ID
ecmcEpicsEnvSetCalc("SLAVE_ID", "${ECMC_EC_SLAVE_NUM}+1","%d")

ecmcEpicsEnvSetCalc(ECMC_ECSLAVE_COUNT, "$(ECMC_ECSLAVE_COUNT=0)+1")
