#==============================================================================
# addDomain.cmd
#-d /**
#-d   \brief Script for adding an EtherCAT domain. 
#-d   \details Adds an EtherCAT domain.
#-d   \author Anders Sandström
#-d   \file
#-d   \param EXE_RATE (optional) Execution rate [cycles] defaults 0 (same EC_RATE)
#-d   \param EXE_OFFSET (optional) Execution offset cycles [cycles] defaults 0
#-d   \param ALLOW_OFFLINE (optional) Allow domain to be offline defaults 0
#-d   \note All EtherCAT entries generated after this command will be assigned 
#-d    to the new domain.
#-d
#-d   \note Hardware changing state (on/off-line) can have negative effects on
#-d         other hardware and DC clocks.
#-d */

ecmcConfigOrDie "Cfg.EcAddDomain(${EXE_RATE=0},${EXE_OFFSET=0})"
ecmcConfigOrDie "Cfg.EcSetDomainAllowOffline(${ALLOW_OFFLINE=0})"
#- Write warning if needed
ecmcEpicsEnvSetCalcTernary(WRITE_WARNING, "${ALLOW_OFFLINE=0}>0","","#-")
${WRITE_WARNING="#-"}# 
${WRITE_WARNING="#-"}# WARNING: Domains/slaves going on/off-line can affect other domains and DC-clocks. 
${WRITE_WARNING="#-"}#
${WRITE_WARNING="#-"}ecmcLogBufferWrite("WARNING","Domains/slaves going on/off-line can affect other domains and DC-clocks.")
epicsEnvUnset(WRITE_WARNING)

#- Increase index of current domain
ecmcEpicsEnvSetCalc(ECMC_EC_DOMAIN_CURRENT_ID,"${ECMC_EC_DOMAIN_CURRENT_ID=0}+1")
ecmcFileExist("ecmcEcDomain.db",1,1)
ecmcEpicsEnvSetCalcTernary(ECMC_DOMAIN_FAIL_PORT,"${ECMC_EC_DOMAIN_FAIL_RTLOG=0}=1 and ${ECMC_SIM=0}=0","ecmcRTLog","${ECMC_ASYN_PORT}")
ecmcEpicsEnvSetCalcTernary(ECMC_DOMAIN_FAIL_PREFIX,"${ECMC_EC_DOMAIN_FAIL_RTLOG=0}=1 and ${ECMC_SIM=0}=0","","T_SMP_MS=${ECMC_SAMPLE_RATE_MS}/TYPE=asynInt32/")
ecmcEpicsEnvSetCalcTernary(ECMC_DOMAIN_FAIL_SUFFIX,"${ECMC_EC_DOMAIN_FAIL_RTLOG=0}=1 and ${ECMC_SIM=0}=0","","?")
dbLoadRecords("ecmcEcDomain.db","P=${ECMC_PREFIX},ECMC_EC_MP=${ECMC_EC_MP=m},PORT=${ECMC_ASYN_PORT},ADDR=0,TIMEOUT=1,MASTER_ID=${ECMC_EC_MASTER_ID},T_SMP_MS=${ECMC_SAMPLE_RATE_MS},TSE=${ECMC_TSE},DOM_ID=${ECMC_EC_DOMAIN_CURRENT_ID=0},DOMAIN_FAIL_PORT=${ECMC_DOMAIN_FAIL_PORT},DOMAIN_FAIL_PREFIX=${ECMC_DOMAIN_FAIL_PREFIX},DOMAIN_FAIL_SUFFIX=${ECMC_DOMAIN_FAIL_SUFFIX}")
epicsEnvUnset(ECMC_DOMAIN_FAIL_PORT)
epicsEnvUnset(ECMC_DOMAIN_FAIL_PREFIX)
epicsEnvUnset(ECMC_DOMAIN_FAIL_SUFFIX)

ecmcEpicsEnvSetCalc(ECMC_ECDOMAIN_COUNT, "$(ECMC_ECDOMAIN_COUNT=1)+1")
