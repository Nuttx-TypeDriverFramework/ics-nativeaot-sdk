#ifndef ICS_NATIVEAOT_BOOT_CONTEXT_H
#define ICS_NATIVEAOT_BOOT_CONTEXT_H

#include <stdbool.h>
#include <stdint.h>

#include <ics/nativeaot/loader/boot_manifest.h>

#ifdef __cplusplus
extern "C"
{
#endif

    enum IcsBootImageState
    {
        ICS_BOOT_IMAGE_EMPTY = 0,
        /* Integrity checked and materialized, identity not assigned yet. */
        ICS_BOOT_IMAGE_PREPARED = 1,
        /* Manifest identity assigned; ready for the NativeAOT loader. */
        ICS_BOOT_IMAGE_READY = 2,
    };

    struct IcsBootImage
    {
        uint8_t Role;
        uint8_t Source;
        uint8_t State;
        uint8_t Reserved;
        uint32_t StorageLocator;
        uintptr_t ImageStart;
        uintptr_t ImageEnd;
    };

    struct __attribute__((aligned(32))) IcsBootContext
    {
        struct IcsBootManifestRecord Manifest;
        volatile uint32_t ManifestReady;
        struct IcsBootImage Images[ICS_BOOT_MANIFEST_MAX_IMAGES];
    };

#define ICS_BOOT_CONTEXT_MANIFEST_EMPTY 0u
#define ICS_BOOT_CONTEXT_MANIFEST_READY 1u

    /* Hardware debuggers write Manifest first and ManifestReady last. The
     * NativeAOT worker resolves Images in its own task context. */
    extern struct IcsBootContext g_ics_boot_context;

#if defined(__cplusplus)
    static_assert(offsetof(struct IcsBootContext, Manifest) == 0,
                  "Boot Context manifest offset changed");
    static_assert(offsetof(struct IcsBootContext, ManifestReady) == 28,
                  "Boot Context ready flag offset changed");
    static_assert(offsetof(struct IcsBootContext, Images) == 32,
                  "Boot Context images offset changed");
    static_assert(sizeof(struct IcsBootContext) == 64,
                  "Boot Context size changed");
#else
_Static_assert(offsetof(struct IcsBootContext, Manifest) == 0,
               "Boot Context manifest offset changed");
_Static_assert(offsetof(struct IcsBootContext, ManifestReady) == 28,
               "Boot Context ready flag offset changed");
_Static_assert(offsetof(struct IcsBootContext, Images) == 32,
               "Boot Context images offset changed");
_Static_assert(sizeof(struct IcsBootContext) == 64,
               "Boot Context size changed");
#endif

    int ics_boot_context_initialize(bool debug_mode);
    int ics_boot_context_prepare_persistent(void);
    int ics_boot_context_verify_image(uintptr_t storage_address);
    int ics_boot_context_set_runtime_manifest(
        const struct IcsBootManifestRecord *manifest);
    int ics_boot_context_wait(void);

#ifdef __cplusplus
}
#endif

#endif /* ICS_NATIVEAOT_BOOT_CONTEXT_H */
