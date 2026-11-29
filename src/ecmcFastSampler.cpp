// Optional sampler records: detect the actual port, not the ECMC version.
#include <asynDriver.h>
#include <dbAccess.h>
#include <iocsh.h>
#include <epicsExport.h>
#include <cstdio>
#include <string>

static void loadSampler(const iocshArgBuf *args) {
    if (!args[0].sval || !args[1].sval) return;
    asynUser *user=pasynManager->createAsynUser(nullptr,nullptr);
    if (!user) return;
    const bool connected=pasynManager->connectDevice(user,"ecmcSampler",0)==asynSuccess;
    if (connected) pasynManager->disconnect(user);
    pasynManager->freeAsynUser(user);
    if (!connected) return;
    const std::string macros=std::string("P=")+args[1].sval;
    if (dbLoadRecords(args[0].sval,macros.c_str()))
        std::fprintf(stderr,"ECMC sampler: optional database load failed\n");
}
static const iocshArg dbArg={"database",iocshArgString};
static const iocshArg prefixArg={"prefix",iocshArgString};
static const iocshArg *const args[]={&dbArg,&prefixArg};
static const iocshFuncDef def={"ecmccfgLoadSampler",2,args};
static void registerSampler() { iocshRegister(&def,loadSampler); }
epicsExportRegistrar(registerSampler);
