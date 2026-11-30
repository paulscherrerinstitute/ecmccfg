#- TESTED
epicsEnvSet("ECMC_EC_HWTYPE",        "MO7062-0100")
epicsEnvSet("ECMC_EC_VENDOR_ID",     "0x00000002")
epicsEnvSet("ECMC_EC_PRODUCT_ID",    "0x8154f18b")
epicsEnvSet("ECMC_EC_COMP_TYPE"      "EL7062")
#- MO7062 PDO maps are fixed/read-only; mapping warnings are expected.
#- verify slave
ecmcFileExist(${ecmccfg_DIR}slaveVerify.cmd,1)
${SCRIPTEXEC} ${ecmccfg_DIR}slaveVerify.cmd

#- Load standard cfg
ecmcFileExist(${ecmccfg_DIR}ecmcEX7062.cmd,1)
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcEX7062.cmd

#- Use the published 5 A output rating and the ESI's 10 A amplifier sum rating.
ecmcConfigOrDie "Cfg.EcAddStartupSdoU32SumCheck(${ECMC_EC_SLAVE_NUM},0x8011,0x34,0x8111,0x34,5000,10000)"
