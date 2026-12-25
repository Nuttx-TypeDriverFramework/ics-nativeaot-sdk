#ifndef ICS_NATIVEAOT_BOOT_STORAGE_H
#define ICS_NATIVEAOT_BOOT_STORAGE_H

/* NativeAOT SD GPT partition names. */

#define SD_GPT_BOOT_MANIFEST_PART "bootmanifest"
#define SD_GPT_IMAGE1_PART        "image1"
#define SD_GPT_IMAGE2_PART        "image2"
#define SD_GPT_ACTIVE_PART        "activeCodeArea"
#define SD_GPT_FS_PART            "data"

/* NativeAOT boot block-device paths created from the GPT names above. */

#define ICS_BOOT_MANIFEST_SD_PATH "/dev/" SD_GPT_BOOT_MANIFEST_PART
#define ICS_BOOT_IMAGE1_PATH      "/dev/" SD_GPT_IMAGE1_PART
#define ICS_BOOT_IMAGE2_PATH      "/dev/" SD_GPT_IMAGE2_PART
#define ICS_BOOT_DATA_PATH        "/dev/" SD_GPT_FS_PART

#endif /* ICS_NATIVEAOT_BOOT_STORAGE_H */
