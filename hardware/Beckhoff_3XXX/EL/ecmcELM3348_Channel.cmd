#- ELM3348 fixed PDO layout. The last status word is padding.
ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,${STATUS_PDO},${STATUS_ENTRY},0x01,U8,sampleCount${CH_ID})"
#- Status byte starts at subindex 0x09 and includes the reserved bit and cycle counter.
ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,${STATUS_PDO},${STATUS_ENTRY},0x09,U8,status${CH_ID})"
ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,${STATUS_PDO},0x0000,0x00,U16,statusWordPadding${CH_ID},0)"

#- The ESI assigns a timestamp PDO only to channel 1.
${TIMESTAMP_CMD}ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,0x1a09,0x6005,0x01,U32,timestamp01_l32)"
${TIMESTAMP_CMD}ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,0x1a09,0x6005,0x02,U32,timestamp01_u32)"

ecmcConfigOrDie "Cfg.EcAddEntryDT(${ECMC_EC_SLAVE_NUM},${ECMC_EC_VENDOR_ID},${ECMC_EC_PRODUCT_ID},2,3,${VALUE_PDO},${VALUE_ENTRY},0x01,F32,analogInput${CH_ID})"
ecmcConfigOrDie "Cfg.EcAddEntryAlias(${ECMC_EC_SLAVE_NUM},analogInput${CH_ID},AI${CH_ID})"
