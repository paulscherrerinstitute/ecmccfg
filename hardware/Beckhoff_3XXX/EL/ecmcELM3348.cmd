#- Draft ELM3348-0000 configuration, based on Beckhoff ELM334x.xml revision 0x00100000.
#- Default SM3 assignment: eight single-sample REAL channels and channel 1 timestamp.
#- Use the terminal's configured measurement ranges.
#- DC is enabled by default. Use OPT="DC=0" in addSlave.cmd for SM-Synchronous operation.

epicsEnvSet("ECMC_EC_HWTYPE", "ELM3348")
epicsEnvSet("ECMC_EC_VENDOR_ID", "0x2")
epicsEnvSet("ECMC_EC_PRODUCT_ID", "0x50218349")

${SCRIPTEXEC} ${ecmccfg_DIR}slaveVerify.cmd

${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=01,STATUS_PDO=0x1a00,STATUS_ENTRY=0x6000,VALUE_PDO=0x1a0b,VALUE_ENTRY=0x6003,TIMESTAMP_CMD="
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=02,STATUS_PDO=0x1a13,STATUS_ENTRY=0x6010,VALUE_PDO=0x1a1e,VALUE_ENTRY=0x6013,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=03,STATUS_PDO=0x1a26,STATUS_ENTRY=0x6020,VALUE_PDO=0x1a31,VALUE_ENTRY=0x6023,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=04,STATUS_PDO=0x1a39,STATUS_ENTRY=0x6030,VALUE_PDO=0x1a44,VALUE_ENTRY=0x6033,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=05,STATUS_PDO=0x1a4c,STATUS_ENTRY=0x6040,VALUE_PDO=0x1a57,VALUE_ENTRY=0x6043,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=06,STATUS_PDO=0x1a5f,STATUS_ENTRY=0x6050,VALUE_PDO=0x1a6a,VALUE_ENTRY=0x6053,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=07,STATUS_PDO=0x1a72,STATUS_ENTRY=0x6060,VALUE_PDO=0x1a7d,VALUE_ENTRY=0x6063,TIMESTAMP_CMD=#- "
${SCRIPTEXEC} ${ecmccfg_DIR}ecmcELM3348_Channel.cmd "CH_ID=08,STATUS_PDO=0x1a85,STATUS_ENTRY=0x6070,VALUE_PDO=0x1a90,VALUE_ENTRY=0x6073,TIMESTAMP_CMD=#- "

#- Use the EtherCAT cycle and the same SYNC offset macros as other ELM terminals.
ecmcEpicsEnvSetCalcTernary(ECMC_ELM3348_DC_CMD,"${DC=1}=1","","#- ")
${ECMC_ELM3348_DC_CMD}ecmcEpicsEnvSetCalc("ECMC_TEMP_PERIOD_NANO_SECS",1000/${ECMC_EC_SAMPLE_RATE=1000}*1E6)
${ECMC_ELM3348_DC_CMD}ecmcConfigOrDie "Cfg.EcSlaveConfigDC(${ECMC_EC_SLAVE_NUM},0x700,${ECMC_TEMP_PERIOD_NANO_SECS=0},${ECMC_SYNC_0_OFFSET_NS=0},${ECMC_SYNC_1_PERIOD_NS=0},${ECMC_SYNC_1_OFFSET_NS=0})"
epicsEnvUnset(ECMC_TEMP_PERIOD_NANO_SECS)
epicsEnvUnset(ECMC_ELM3348_DC_CMD)

#- Default caQtDM panel for eight scalar input channels.
epicsEnvSet("ECMC_HW_PANEL" "ELM3xx8_Scalar")
