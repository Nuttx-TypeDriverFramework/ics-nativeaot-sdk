#ifndef ICS_NATIVEAOT_BOOT_MANIFEST_H
#define ICS_NATIVEAOT_BOOT_MANIFEST_H

#include <stddef.h>
#include <stdint.h>

#include <ics/nativeaot/loader/boot_storage.h>

#ifdef __cplusplus
extern "C"
{
#endif

#define ICS_BOOT_MANIFEST_MAGIC 0x4e414d42u /* "BMAN" little-endian */
#define ICS_BOOT_MANIFEST_VERSION 1u
#define ICS_BOOT_MANIFEST_MAX_IMAGES 2u

    enum IcsImageRoleValue
    {
        ICS_IMAGE_ROLE_NONE = 0,
        ICS_IMAGE_ROLE_FULL = 1,
        ICS_IMAGE_ROLE_FROZENCORE = 2,
        ICS_IMAGE_ROLE_USERAPP = 3,
    };

    // 告知这个镜像在OS刚启动时 在哪里。是NOR？SD卡？还是在SDRAM了。
    enum IcsImageSourceValue
    {
        ICS_IMAGE_SOURCE_NONE = 0,
        ICS_IMAGE_SOURCE_NOR = 1,
        ICS_IMAGE_SOURCE_SD = 2,
        ICS_IMAGE_SOURCE_SDRAM = 3,
    };

    enum IcsBootManifestStorage
    {
        ICS_BOOT_MANIFEST_STORAGE_NOR = 1,
        ICS_BOOT_MANIFEST_STORAGE_SD = 2,
    };

#if defined(__GNUC__)
#define ICS_BOOT_PACKED __attribute__((packed))
#else
#define ICS_BOOT_PACKED
#endif

    struct ICS_BOOT_PACKED IcsBootImageRecord
    {
        uint8_t Role;
        uint8_t Source;
        uint16_t Reserved;
        uint32_t StorageLocator; // 镜像目前的存储地址
    };

    struct ICS_BOOT_PACKED IcsBootManifestRecord
    {
        uint32_t Magic;
        uint16_t Version;
        uint16_t Reserved;
        struct IcsBootImageRecord Images[ICS_BOOT_MANIFEST_MAX_IMAGES];
        uint32_t RecordCrc32;
    };

    struct IcsBootManifestBackend
    {
        void *Context;
        int (*Read)(void *context, struct IcsBootManifestRecord *record);
        int (*Write)(void *context, const struct IcsBootManifestRecord *record);
    };

    struct IcsBootBoardCapabilities
    {
        const struct IcsBootManifestBackend *NorBootManifest;
        const struct IcsBootManifestBackend *SdBootManifest;
    };

#if defined(__cplusplus)
    static_assert(sizeof(struct IcsBootImageRecord) == 8,
                  "IcsBootImageRecord wire size changed");
    static_assert(sizeof(struct IcsBootManifestRecord) == 28,
                  "IcsBootManifestRecord wire size changed");
#else
_Static_assert(sizeof(struct IcsBootImageRecord) == 8,
               "IcsBootImageRecord wire size changed");
_Static_assert(sizeof(struct IcsBootManifestRecord) == 28,
               "IcsBootManifestRecord wire size changed");
#endif

    /* Every supported board provides its storage capabilities. */
    const struct IcsBootBoardCapabilities *
    ics_board_get_boot_capabilities(void);

    uint32_t ics_boot_manifest_crc32(const void *data, size_t size);
    int ics_boot_manifest_validate(const struct IcsBootManifestRecord *record);
    int ics_boot_manifest_load_record(struct IcsBootManifestRecord *out_record);
    int ics_boot_manifest_store_record(
        const struct IcsBootManifestRecord *record,
        enum IcsBootManifestStorage storage);

    int ics_boot_manifest_sd_read(
        void *context, struct IcsBootManifestRecord *record);
    int ics_boot_manifest_sd_write(
        void *context, const struct IcsBootManifestRecord *record);

#ifdef __cplusplus
}
#endif

#endif /* ICS_NATIVEAOT_BOOT_MANIFEST_H */
