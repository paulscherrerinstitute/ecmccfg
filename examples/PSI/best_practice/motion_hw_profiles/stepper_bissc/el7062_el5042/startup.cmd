#- Example config for closed loop CSP with position control
require ecmccfg "ENG_MODE=1,ASYN_STAGGER=balanced"
epicsEnvSet("ECMC_CFG_TOOL","jinja")

#- DO to feed limit switches
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,       "SLAVE_ID=2,HW_DESC=EL2819"
epicsEnvSet(BO_SID,${ECMC_EC_SLAVE_NUM})

#- Stepper drive
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,       "HW_DESC=EL7062_CSP"
${SCRIPTEXEC} ${ecmccfg_DIR}applyComponent.cmd  "COMP=Motor-Generic-2Phase-Stepper, CH_ID=1, MACROS='I_MAX_MA=1000, I_STDBY_MA=100, U_NOM_MV=24000,L_COIL_UH=3050,R_COIL_MOHM=2630'"
#- Use autotune to get the controller parameters, resistance, and inductance (trigger in hw expert panel)
#- Then copy the MACROS field from panel and apply it with "Drive-Generic-Ctrl-Params" like below
#- Note: "Motor-Generic-2Phase-Stepper" also requires defining R and L (put any value).
${SCRIPTEXEC} ${ecmccfg_DIR}applyComponent.cmd  "COMP=Drive-Generic-Ctrl-Params,    CH_ID=1, MACROS='L_COIL_UH=3100,R_COIL_MOHM=2620,I_TI=12,I_KP=59,V_TI=150,V_KP=176,P_KP=10'"

#- Must tell ecmc that channel is not used since otherwise monitoring of SDO settings will prevent IOC from start
${SCRIPTEXEC} ${ecmccfg_DIR}applyComponent.cmd  "COMP=Generic-Ch-Not-Used,          CH_ID=2'"
epicsEnvSet(DRV_SID,${ECMC_EC_SLAVE_NUM})

#- BISS-C
${SCRIPTEXEC} ${ecmccfg_DIR}addSlave.cmd,       "HW_DESC=EL5042"
${SCRIPTEXEC} ${ecmccfg_DIR}applyComponent.cmd  "COMP=Encoder-RLS-LA11-26bit-BISS-C,CH_ID=1"
epicsEnvSet(ENC_SID,${ECMC_EC_SLAVE_NUM})

epicsEnvSet("HP_DRV_SID","${DRV_SID}")
epicsEnvSet("HP_ENC_SID","${ENC_SID}")
epicsEnvSet("HP_ENC_CHANNEL","1")
epicsEnvSet("HP_DRV_CH","1")
epicsEnvSet("HP_ENC_CH","1")
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd,   "FILE=./cfg/axis.yaml,              DEV=${IOC}, AX_NAME=M1, AXIS_ID=1, DRV_SID=${DRV_SID}, ENC_SID=${ENC_SID}, ENC_CH=01, BO_SID=${BO_SID}"
epicsEnvSet("HP_ENC_SID","${DRV_SID}")
epicsEnvSet("HP_ENC_CHANNEL","1")
epicsEnvSet("HP_DRV_CH","1")
epicsEnvSet("HP_ENC_CH","1")
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlEnc.cmd,    "FILE=./cfg/enc_open_loop.yaml,     DEV=${IOC}, ENC_SID=${DRV_SID}"
