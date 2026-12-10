// QNN's per-client performance request for real-time frame generation. Only its
// headers are used at build time. The HTP backend is already loaded by Vela.
#include "gfx_vk_vela.h"
#if __has_include(<HTP/QnnHtpDevice.h>)
#include <dlfcn.h>
#include <QnnInterface.h>
#include <HTP/QnnHtpCommon.h>
#include <HTP/QnnHtpDevice.h>

static QnnHtpDevice_PerfInfrastructure_t *infra;
static uint32_t client;
static int active, unavailable;

static QnnHtpDevice_PerfInfrastructure_t *get_perf(void) {
    void *lib = dlopen("libQnnHtp.so", RTLD_NOW | RTLD_NOLOAD);
    if (!lib) return NULL;
    typeof(&QnnInterface_getProviders) providers = dlsym(lib, "QnnInterface_getProviders");
    const QnnInterface_t **list = NULL;
    uint32_t count = 0;
    QnnHtpDevice_PerfInfrastructure_t *perf = NULL;
    if (providers && providers(&list, &count) == QNN_SUCCESS) {
        for (uint32_t i = 0; i < count; ++i) {
            const QnnInterface_t *p = list[i];
            QnnDevice_Infrastructure_t device = NULL;
            if (p->backendId == QNN_BACKEND_ID_HTP && p->apiVersion.coreApiVersion.major == QNN_API_VERSION_MAJOR &&
                p->apiVersion.coreApiVersion.minor >= QNN_API_VERSION_MINOR && p->QNN_INTERFACE_VER_NAME.deviceGetInfrastructure &&
                p->QNN_INTERFACE_VER_NAME.deviceGetInfrastructure(&device) == QNN_SUCCESS && device &&
                device->infraType == QNN_HTP_DEVICE_INFRASTRUCTURE_TYPE_PERF) {
                perf = &device->perfInfra;
                break;
            }
        }
    }
    dlclose(lib);   // Vela retains its dlopen reference for the life of the process.
    return perf;
}

void vk_vela_power(int on) {
    if (on == active || unavailable) return;
    if (!on) {
        if (infra->destroyPowerConfigId(client) == QNN_SUCCESS) active = 0;
        return;
    }
    if (!infra) infra = get_perf();
    if (infra && infra->createPowerConfigId && infra->setPowerConfig && infra->destroyPowerConfigId &&
        infra->createPowerConfigId(0, 0, &client) == QNN_SUCCESS) {
        QnnHtpPerfInfrastructure_PowerConfig_t config = {
            .option = QNN_HTP_PERF_INFRASTRUCTURE_POWER_CONFIGOPTION_DCVS_V3,
            .dcvsV3Config = {.contextId = client, .setDcvsEnable = 1, .dcvsEnable = 1,
                .powerMode = QNN_HTP_PERF_INFRASTRUCTURE_POWERMODE_ADJUST_UP_DOWN,
                .setBusParams = 1, .busVoltageCornerMin = DCVS_VOLTAGE_VCORNER_NOM,
                .busVoltageCornerTarget = DCVS_VOLTAGE_VCORNER_TURBO, .busVoltageCornerMax = DCVS_VOLTAGE_VCORNER_TURBO,
                .setCoreParams = 1, .coreVoltageCornerMin = DCVS_VOLTAGE_VCORNER_NOM,
                .coreVoltageCornerTarget = DCVS_VOLTAGE_VCORNER_TURBO, .coreVoltageCornerMax = DCVS_VOLTAGE_VCORNER_TURBO}};
        const QnnHtpPerfInfrastructure_PowerConfig_t *requests[] = {&config, NULL};
        if (infra->setPowerConfig(client, requests) == QNN_SUCCESS) {
            active = 1;
            VKLOG("[fg] Vela HTP streaming performance request active");
            return;
        }
        infra->destroyPowerConfigId(client);
    }
    unavailable = 1;
    VKLOG("[fg] Vela HTP performance request unavailable; using device defaults");
}
#else
void vk_vela_power(int on) { (void)on; }
#endif
