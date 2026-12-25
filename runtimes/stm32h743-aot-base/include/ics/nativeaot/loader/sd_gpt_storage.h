#ifndef ICS_NATIVEAOT_SD_GPT_STORAGE_H
#define ICS_NATIVEAOT_SD_GPT_STORAGE_H

#include <ics/nativeaot/loader/boot_storage.h>

#ifdef __cplusplus
extern "C" {
#endif

#define ICS_SD_RAW_BLOCK_DEV "/dev/sd0"
#define ICS_SD_MOUNT_POINT   "/mnt/sd0"

/* Ensure raw_block_dev has the NativeAOT 5-partition GPT layout, register
 * /dev/{bootmanifest,image1,image2,activeCodeArea,data}, format /dev/data
 * as FAT32 if freshly partitioned or unformatted, mount it at mount_point,
 * and ensure <mount_point>/ics exists.
 *
 * Passing NULL for raw_block_dev or mount_point defaults to
 * ICS_SD_RAW_BLOCK_DEV / ICS_SD_MOUNT_POINT.
 *
 * Preconditions:
 * - mount_point must be dedicated to /dev/data (not shared with unrelated
 *   mounts or non-directory pseudo-FS nodes).
 * - Callers must not hold open file descriptors on
 *   /dev/{bootmanifest,image1,image2,activeCodeArea,data} while refreshing
 *   or re-partitioning the media.
 *
 * Thread-safety: calls are serialized internally by a mutex; safe to call
 * concurrently or repeatedly from task context (not ISR-safe).
 *
 * Returns 0 on success or a negative errno on failure without modifying the
 * media when absent, read-only, unsupported, or reporting I/O errors.
 */
int ics_sd_storage_init(const char *raw_block_dev, const char *mount_point);

#ifdef __cplusplus
}
#endif

#endif /* ICS_NATIVEAOT_SD_GPT_STORAGE_H */
