# Independent virtual axes. Never load in hardware IOC.
require ecmc_plugin_grbl ${GRBL_TEST_VER=}
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd "FILE=./cfg/grbl_axis.yaml,AX_ID=14,AX_NAME=GRBL_X"
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd "FILE=./cfg/grbl_axis.yaml,AX_ID=15,AX_NAME=GRBL_Y"
ecmcConfigOrDie "Cfg.SetAxisTrajSourceType(14,1)"
ecmcConfigOrDie "Cfg.SetAxisTrajSourceType(15,1)"
epicsEnvSet("GRBL_CONFIG","X_AXIS=14;Y_AXIS=15;ENABLE=0;AUTO_ENABLE=0;AUTO_START=0;DBG_PRINT=0;")
${SCRIPTEXEC} ${ecmccfg_DIR}loadPlugin.cmd "PLUGIN_ID=11,FILE=${ecmc_plugin_grbl_DIR}lib/${EPICS_HOST_ARCH}/libecmc_plugin_grbl.so,CONFIG='${GRBL_CONFIG}'"
dbLoadRecords("${ecmc_plugin_grbl_DIR}db/ecmcGrbl.template","P=${ECMC_PREFIX}")
ecmcGrblLoadConfigFile("./cfg/grbl_settings.cfg",0)
ecmcGrblLoadGCodeFile("./cfg/grbl_test.nc",0)
${SCRIPTEXEC} ${ecmccfg_DIR}loadPLCFile.cmd "FILE=./cfg/grbl_test.plc,PLC_ID=4,SAMPLE_RATE_MS=10,START_AFTER_EPICS=1"
dbLoadRecords("./grbl-test.db","P=${ECMC_PREFIX},PORT=${ECMC_ASYN_PORT}")
epicsEnvUnset(GRBL_CONFIG)
