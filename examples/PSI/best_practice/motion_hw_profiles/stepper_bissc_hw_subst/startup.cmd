##############################################################################
## Example config for EL7041 and EL5042 using loadSubstConfig.cmd

require ecmccfg "ENG_MODE=1,ASYN_STAGGER=balanced"
epicsEnvSet("ECMC_CFG_TOOL","jinja")

##############################################################################
# - apply hardware configuration
${SCRIPTEXEC} ${ecmccfg_DIR}loadSubstConfig.cmd,  "FILE=cfg/hw.subs"

##############################################################################
# - motion
epicsEnvSet("HP_DRV_SID","7")
epicsEnvSet("HP_ENC_SID","2")
epicsEnvSet("HP_ENC_CHANNEL","1")
epicsEnvSet("HP_DRV_CH","1")
epicsEnvSet("HP_ENC_CH","1")
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlAxis.cmd,   "FILE=./cfg/axis.yaml,               DEV=${IOC}, AX_NAME=M1, AXIS_ID=1, DRV_SID=7, ENC_SID=2, ENC_CH=01, BO_SID=5, BO_CH=01"
epicsEnvSet("HP_DRV_SID","7")
epicsEnvSet("HP_ENC_CHANNEL","1")
epicsEnvSet("HP_DRV_CH","1")
epicsEnvSet("HP_ENC_CH","1")
${SCRIPTEXEC} ${ecmccfg_DIR}loadYamlEnc.cmd,    "FILE=./cfg/enc_open_loop.yaml,      DEV=${IOC}, DRV_SID=7"
