/* Shared ICS NativeAOT user image header instance. */
#include <ics/NativeAot/loader/nativeaot.h>
#include <ics/NativeAot/loader/OsAotVersion.h>
#include <stdint.h>

#ifndef ICS_USER_AOT_VENDOR_STRING
#define ICS_USER_AOT_VENDOR_STRING "ICS AOT Image"
#endif

extern void *ics_user_get_export_address(const char *name);

#define ICS_CONCAT_SYMBOL_INNER(prefix, name) prefix##name
#define ICS_CONCAT_SYMBOL(prefix, name) ICS_CONCAT_SYMBOL_INNER(prefix, name)

#if defined(ICS_NATIVEAOT_IMAGE_FULL)
#define ICS_IMAGE_SYMBOL_PREFIX __ics_full_
#elif defined(ICS_NATIVEAOT_IMAGE_FROZENCORE)
#define ICS_IMAGE_SYMBOL_PREFIX __ics_frozencore_
#elif defined(ICS_NATIVEAOT_IMAGE_USERAPP)
#define ICS_IMAGE_SYMBOL_PREFIX __ics_userapp_
#else
#error "IcsUserAotImageHeader requires Full, FrozenCore, or UserApp image kind"
#endif

#define ICS_IMAGE_SYMBOL(name) ICS_CONCAT_SYMBOL(ICS_IMAGE_SYMBOL_PREFIX, name)

extern const uint8_t ICS_IMAGE_SYMBOL(image_start);
extern const uint8_t ICS_IMAGE_SYMBOL(image_end);

extern const uint8_t __start___managedcode;
extern const uint8_t __stop___managedcode;
extern const uint8_t __start___unbox;
extern const uint8_t __stop___unbox;
extern void *__start___modules[];
extern void *__stop___modules[];

extern const uint8_t ICS_IMAGE_SYMBOL(exidx_start);
extern const uint8_t ICS_IMAGE_SYMBOL(exidx_end);
extern const uint8_t ICS_IMAGE_SYMBOL(extab_start);
extern const uint8_t ICS_IMAGE_SYMBOL(extab_end);
extern const uint8_t ICS_IMAGE_SYMBOL(hydrated_start);
extern const uint8_t ICS_IMAGE_SYMBOL(hydrated_end);
extern const uint8_t ICS_IMAGE_SYMBOL(data_load_start);
extern const uint8_t ICS_IMAGE_SYMBOL(data_run_start);
extern const uint8_t ICS_IMAGE_SYMBOL(data_run_end);
extern const uint8_t ICS_IMAGE_SYMBOL(bss_start);
extern const uint8_t ICS_IMAGE_SYMBOL(bss_end);

__attribute__((used, section(".ics_nativeaot_user_header")))
const struct IcsUserAotImageHeader g_icsUserAotImageHeader = {
    .Magic = ICS_USER_AOT_IMAGE_MAGIC,
    .HeaderCrc32 = 0,
    .OsAotRuntimeVersion = OS_AOT_RUNTIME_VERSION,
    .ImageCRC32 = 0,
    .ImageStart = (void *)&ICS_IMAGE_SYMBOL(image_start),
    .ImageEnd = (void *)&ICS_IMAGE_SYMBOL(image_end),
    .GetExportAddress = ics_user_get_export_address,
    .VendorString = ICS_USER_AOT_VENDOR_STRING,

    .ManagedCodeStart = (void *)&__start___managedcode,
    .ManagedCodeEnd = (void *)&__stop___managedcode,
    .UnboxCodeStart = (void *)&__start___unbox,
    .UnboxCodeEnd = (void *)&__stop___unbox,

    .ModulesStart = (void *)__start___modules,
    .ModulesEnd = (void *)__stop___modules,

    .ExidxStart = (void *)&ICS_IMAGE_SYMBOL(exidx_start),
    .ExidxEnd = (void *)&ICS_IMAGE_SYMBOL(exidx_end),
    .ExtabStart = (void *)&ICS_IMAGE_SYMBOL(extab_start),
    .ExtabEnd = (void *)&ICS_IMAGE_SYMBOL(extab_end),

    .HydratedStart = (void *)&ICS_IMAGE_SYMBOL(hydrated_start),
    .HydratedEnd = (void *)&ICS_IMAGE_SYMBOL(hydrated_end),

    .DataSectionLoadStart = (void *)&ICS_IMAGE_SYMBOL(data_load_start),
    .DataSectionRunStart = (void *)&ICS_IMAGE_SYMBOL(data_run_start),
    .DataSectionRunEnd = (void *)&ICS_IMAGE_SYMBOL(data_run_end),
    .BssSectionRunStart = (void *)&ICS_IMAGE_SYMBOL(bss_start),
    .BssSectionRunEnd = (void *)&ICS_IMAGE_SYMBOL(bss_end),
};
