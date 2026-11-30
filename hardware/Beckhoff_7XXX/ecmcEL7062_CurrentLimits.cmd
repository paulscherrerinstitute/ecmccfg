# Beckhoff EL7062/ED7062 configured motor currents in mA. FAN=1 requires a ZB8610.
ecmcEpicsEnvSetCalcTernary(ECMC_EL7062_BAD_FAN,"('${FAN}'!='0' and '${FAN}'!='1')","","#- ")
${ECMC_EL7062_BAD_FAN}ecmcExit Error: EL7062/ED7062 FAN must be 0 or 1
epicsEnvUnset(ECMC_EL7062_BAD_FAN)

# Fan configuration is shared by both channels and is downloaded once per slave.
ecmcConfigOrDie "Cfg.EcAddSdo(${ECMC_EC_SLAVE_NUM},0xf800,0x18,${FAN},1)"

# Retain the fan selection per slave for component calls with an explicit COMP_S_ID.
epicsEnvSet(ECMC_S${ECMC_EC_SLAVE_NUM}_EL7062_FAN,"${FAN}")
ecmcEpicsEnvSetCalcTernary(ECMC_EL7062_MAX_EACH,"${FAN}=1",6000,5000)
ecmcEpicsEnvSetCalcTernary(ECMC_EL7062_MAX_SUM,"${FAN}=1",10000,6000)
ecmcConfigOrDie "Cfg.EcAddStartupSdoU32SumCheck(${ECMC_EC_SLAVE_NUM},0x8011,0x34,0x8111,0x34,${ECMC_EL7062_MAX_EACH},${ECMC_EL7062_MAX_SUM})"
epicsEnvUnset(ECMC_EL7062_MAX_EACH)
epicsEnvUnset(ECMC_EL7062_MAX_SUM)
