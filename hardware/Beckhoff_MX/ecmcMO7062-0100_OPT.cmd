#-d /**
#-d   \brief Option-driven two-channel MO7062-0100; legacy descriptor is unchanged.
#-d   \details See hugo/content/manual/knowledgebase/hardware/EX7062_OPT.md.
#-d   \param MODE CSV (default), CSP or CST; MO currently supports CSV only.
#-d   \param TP, ENC2 0/1, default 1; suffix _1/_2 overrides a channel.
#-d   \param INPUTS Must be 0 (default); MO7062 has no digital inputs.
#-d   \param DIAG Shared voltage/temperature, default 1.
#-d   \param EXT_DIAG Actual velocity/torque and CSP following error, default 0.
#-d   \param TP_DC Touch-probe 1 timestamps, default 0; requires TP=1.
#-d   \param AUTOTUNE Load tuning records, default 1.
#-d */
epicsEnvSet(ECMC_EC_HWTYPE,MO7062-0100_OPT)
epicsEnvSet(ECMC_EC_VENDOR_ID,0x2)
epicsEnvSet(ECMC_EC_PRODUCT_ID,0x8154f18b)
epicsEnvSet(ECMC_EC_COMP_TYPE,EL7062)
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcEX7062_OPT.cmd "CAP_TP_DC=0,CAP_INPUTS=0,FIXED_PDOS=1"

#- Use the published 5 A output rating and the ESI's 10 A amplifier sum rating.
ecmcConfigOrDie "Cfg.EcAddStartupSdoU32SumCheck(${ECMC_EC_SLAVE_NUM},0x8011,0x34,0x8111,0x34,5000,10000)"
