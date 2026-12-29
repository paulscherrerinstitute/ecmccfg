#-d /**
#-d   \brief hardware script for ELM3502
#-d   \details 2-channel analog input for bridge measurement; 24 bit, 20 ksps
#-d   Supported signal types (choose via SDO settings):
#-d   * strain gauge - internal bridge completion and supply adjustable 0…5 V:
#-d      * quarter bridge           1 kOhm + 350 Ohm + 120 Ohm, +-2/4/8/32 mV/V (2-/3-wire connection)
#-d      * half bridge              +-2/4/8/16 mV/V (3-/5-wire connection)
#-d      * full bridge              +-2/4/8/32 mV/V (4-/6-wire connection)
#-d   * Voltage:    	            +-10 V, +-80 mV (actually +-10.737V / +-85.9mV), (2-wire connection)
#-d   * Potentiometer:	            potentiometer > 1 kOhm, supply integrated and adjustable 0…5 V (3-/5-wire connection)
#-d   * Temperature (RTD):          PT1000 (2-/3-/4-wire connection)
#-d
#-d   Minimum sample time          = 50000 ns (oversampling rate of 20 in 1 kHz ec rate)
#-d   Maximum Oversampling factor  = 100       (if ec rate is 200 Hz then a NELM of 100 can be used)
#-d
#-d   \author Markus Kristensson
#-d   \file
#-d   \param MODE (optional) -XXXX (default, oversampled array), _Scalar, or _F32_Scalar
#-d */

epicsEnvSet("ECMC_EC_HWTYPE"             "ELM3502")
epicsEnvSet("ECMC_EC_VENDOR_ID"          "0x2")
epicsEnvSet("ECMC_EC_PRODUCT_ID"         "0x50218ce9")
epicsEnvSet("ECMC_EC_REVISION"           "0x00160000")
epicsEnvSet("ECMC_OVER_SAMP_MAX"         "100")
epicsEnvSet("ECMC_SAMP_TIME_MIN"         "50000")

#- Verify slave, including reset
${SCRIPTEXEC} ${ecmccfg_DIR}slaveVerify.cmd "RESET=${ECMC_SLAVE_RESET=true}"

#- Dispatch to -XXXX (array), _Scalar, or _F32_Scalar
ecmcFileExist("${ecmccfg_DIR}ecmcELM3502${MODE=-XXXX}.cmd", 1)
< ${ecmccfg_DIR}ecmcELM3502${MODE=-XXXX}.cmd
