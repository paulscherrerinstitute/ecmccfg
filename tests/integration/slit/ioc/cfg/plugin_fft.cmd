# SIM-only deterministic signal; no changes to motion axes.
require ecmc_plugin_fft ${FFT_TEST_VER=}
${SCRIPTEXEC} ${ecmccfg_DIR}loadPLCFile.cmd "FILE=./cfg/fft_signal.plc,PLC_ID=3,SAMPLE_RATE_MS=1"
epicsEnvSet("FFT_CONFIG","SOURCE=plcs.plc3.static.sineval;NFFT=256;RATE=${TEST_EC_RATE=1000};MODE=TRIGG;ENABLE=0;")
${SCRIPTEXEC} ${ecmccfg_DIR}loadPlugin.cmd "PLUGIN_ID=10,FILE=${ecmc_plugin_fft_DIR}lib/${EPICS_HOST_ARCH}/libecmc_plugin_fft.so,CONFIG='${FFT_CONFIG}'"
dbLoadRecords("ecmcPluginFFT.template","P=${ECMC_PREFIX},INDEX=0,NELM=256")
epicsEnvUnset(FFT_CONFIG)
