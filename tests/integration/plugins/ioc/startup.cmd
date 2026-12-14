# Standalone plugin simulation IOC. Never use with physical hardware.
epicsEnvSet("IOC", "${TEST_IOC=SIMPLUGIN}")
require ecmccfg ${ECMCCFG_TEST_VER=sandst_a} "MASTER_ID=0,ENG_MODE=1,EC_RATE=1000,ECMC_VER=${ECMC_TEST_VER=sandst_a},SIM=1"
on error halt
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=0,HW_DESC=EK1100"
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=1,HW_DESC=EL7062_CSP"
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=2,HW_DESC=EL7062_CSP"
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd "FILE=./axis.yaml,AX_ID=1,SID=1,AX_NAME=CSP"
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd "FILE=./axis.yaml,AX_ID=2,SID=2,AX_NAME=PLC"
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s1.driveStatus01,64)"
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s2.driveStatus01,64)"
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=3,HW_DESC=EL1008"
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=4,HW_DESC=EL2008"
# Safety inputs are active low; initialize both inactive.
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s3.binaryInput01,1)"
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s3.binaryInput02,1)"
require ecmc_plugin_safety ${SAFETY_TEST_VER=0.0.0_test}
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addSS1Group.cmd "NAME=Test,EC_RAMP_DOWN_CMD=ec0.s3.binaryInput01.0,EC_AXES_AT_REST_STAT=ec0.s4.binaryOutput01.0,EC_AXES_LIM_VELO_CMD=ec0.s3.binaryInput02.0,DELAY_MS=500"
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addAxisToSafetyGroup.cmd "NAME=Test,AX_ID=1,VELO_REST_LIM=0.005,VELO_MAX_LIM=0.05"
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addAxisToSafetyGroup.cmd "NAME=Test,AX_ID=2,VELO_REST_LIM=0.005,VELO_MAX_LIM=0.05"
require ecmc_plugin_daq ${DAQ_TEST_VER=0.0.0_test} "PLUGIN_ID=0"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddArray.cmd "NAME=Test"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddChannel.cmd "TYPE=100"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddDataItem.cmd "PARAM=ax1.setpos"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddDataItem.cmd "PARAM=ax1.setpos"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddChannel.cmd "TYPE=200"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQAddDataItem.cmd "PARAM=ec0.s3.binaryInput01"
${SCRIPTEXEC} ${ecmc_plugin_daq_DIR}ecmcDAQFinalizeArray.cmd "NAME=Test"
