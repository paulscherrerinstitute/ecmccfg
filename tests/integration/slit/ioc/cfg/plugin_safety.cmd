# SIM only: active-low external safety interface, not certified safety.
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=23,HW_DESC=EL1008"
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd "SLAVE_ID=24,HW_DESC=EL2008"
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s23.binaryInput01,1)"
ecmcConfigOrDie "Cfg.SimSetValue(ec0.s23.binaryInput02,1)"
require ecmc_plugin_safety ${SAFETY_TEST_VER=3.0.0}
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addSS1Group.cmd "NAME=SlitSS1,EC_RAMP_DOWN_CMD=ec0.s23.binaryInput01.0,EC_AXES_AT_REST_STAT=ec0.s24.binaryOutput01.0,EC_AXES_LIM_VELO_CMD=ec0.s23.binaryInput02.0,DELAY_MS=500"
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addAxisToSafetyGroup.cmd "NAME=SlitSS1,AX_ID=5,VELO_REST_LIM=0.005,VELO_MAX_LIM=0.05"
${SCRIPTEXEC} ${ecmc_plugin_safety_DIR}addAxisToSafetyGroup.cmd "NAME=SlitSS1,AX_ID=6,VELO_REST_LIM=0.005,VELO_MAX_LIM=0.05"
