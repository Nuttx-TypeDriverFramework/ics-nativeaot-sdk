#ifndef ICS_NATIVEAOT_BOOT_CONTEXT_H
#define ICS_NATIVEAOT_BOOT_CONTEXT_H

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#if defined(__has_include)
#  if __has_include(<nuttx/config.h>)
#    include <nuttx/config.h>
#  endif
#else
#  include <nuttx/config.h>
#endif

#include <ics/nativeaot/loader/boot_manifest.h>

#ifdef __cplusplus
extern "C"
{
#endif

#if defined(CONFIG_OS_DCACHE_LINE_BYTES) && (CONFIG_OS_DCACHE_LINE_BYTES > 32)
#  define ICS_BOOT_CACHELINE_SIZE CONFIG_OS_DCACHE_LINE_BYTES
#else
#  define ICS_BOOT_CACHELINE_SIZE 32u
#endif

#define ICS_SWD_DEBUG_REQUEST_MAGIC0 0x44424752u /* "DBGR" */
#define ICS_SWD_DEBUG_REQUEST_MAGIC1 0xA55A1C50u

    /* Placed in .noinit (NOLOAD) so an external SWD debugger can write the
     * 64-bit magic while halted after reset and let the base runtime enter
     * SWD debug handoff mode without touching internal Flash or SD storage. */
    struct __attribute__((aligned(ICS_BOOT_CACHELINE_SIZE))) IcsSwdDebugRequest
    {
        volatile uint32_t Magic0;
        volatile uint32_t Magic1;
        uint32_t Reserved[(ICS_BOOT_CACHELINE_SIZE / sizeof(uint32_t)) - 2u];
    };

    extern struct IcsSwdDebugRequest g_ics_debug_request;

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

    struct __attribute__((aligned(ICS_BOOT_CACHELINE_SIZE))) IcsBootContext
    {
        struct IcsBootManifestRecord Manifest;
        volatile uint32_t ManifestReady;
        struct IcsBootImage Images[ICS_BOOT_MANIFEST_MAX_IMAGES]
            __attribute__((aligned(ICS_BOOT_CACHELINE_SIZE)));
        volatile uint32_t DebugReady
            __attribute__((aligned(ICS_BOOT_CACHELINE_SIZE)));
        uint32_t DebugReserved[(ICS_BOOT_CACHELINE_SIZE / sizeof(uint32_t)) - 1u];
    };

#define ICS_BOOT_CONTEXT_MANIFEST_EMPTY 0u
#define ICS_BOOT_CONTEXT_MANIFEST_READY 1u
#define ICS_BOOT_CONTEXT_DEBUG_NOT_READY 0u
#define ICS_BOOT_CONTEXT_DEBUG_READY 1u

    /* Hardware debuggers write Manifest first and ManifestReady last. The
     * NativeAOT worker resolves Images in its own task context. */
    extern struct IcsBootContext g_ics_boot_context;

#if defined(__cplusplus)
    static_assert((ICS_BOOT_CACHELINE_SIZE >= 32u) &&
                      ((ICS_BOOT_CACHELINE_SIZE &
                        (ICS_BOOT_CACHELINE_SIZE - 1u)) == 0u),
                  "ICS_BOOT_CACHELINE_SIZE must be a power of two >= 32");
    static_assert(sizeof(struct IcsSwdDebugRequest) == ICS_BOOT_CACHELINE_SIZE,
                  "IcsSwdDebugRequest size changed");
    static_assert(offsetof(struct IcsBootContext, Manifest) == 0,
                  "Boot Context manifest offset changed");
    static_assert(offsetof(struct IcsBootContext, ManifestReady) == 28,
                  "Boot Context ready flag offset changed");
    static_assert(offsetof(struct IcsBootContext, Images) ==
                      ICS_BOOT_CACHELINE_SIZE,
                  "Boot Context images offset changed");
    static_assert(offsetof(struct IcsBootContext, DebugReady) ==
                      2u * ICS_BOOT_CACHELINE_SIZE,
                  "Boot Context debug ready offset changed");
    static_assert(sizeof(struct IcsBootContext) == 3u * ICS_BOOT_CACHELINE_SIZE,
                  "Boot Context size changed");
#else
_Static_assert((ICS_BOOT_CACHELINE_SIZE >= 32u) &&
                   ((ICS_BOOT_CACHELINE_SIZE &
                     (ICS_BOOT_CACHELINE_SIZE - 1u)) == 0u),
               "ICS_BOOT_CACHELINE_SIZE must be a power of two >= 32");
_Static_assert(sizeof(struct IcsSwdDebugRequest) == ICS_BOOT_CACHELINE_SIZE,
               "IcsSwdDebugRequest size changed");
_Static_assert(offsetof(struct IcsBootContext, Manifest) == 0,
               "Boot Context manifest offset changed");
_Static_assert(offsetof(struct IcsBootContext, ManifestReady) == 28,
               "Boot Context ready flag offset changed");
_Static_assert(offsetof(struct IcsBootContext, Images) ==
                   ICS_BOOT_CACHELINE_SIZE,
               "Boot Context images offset changed");
_Static_assert(offsetof(struct IcsBootContext, DebugReady) ==
                   2u * ICS_BOOT_CACHELINE_SIZE,
               "Boot Context debug ready offset changed");
_Static_assert(sizeof(struct IcsBootContext) == 3u * ICS_BOOT_CACHELINE_SIZE,
               "Boot Context size changed");
#endif

    bool ics_boot_consume_swd_debug_request(void);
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
