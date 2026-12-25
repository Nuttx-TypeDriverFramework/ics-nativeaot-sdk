#ifndef ICS_USER_AOT_IMAGE_READ_H
#define ICS_USER_AOT_IMAGE_READ_H

#include <ics/nativeaot/loader/nativeaot.h>
#include <ics/nativeaot/loader/OsAotVersion.h>
#include <stdbool.h>

/**
 * 校验镜像头的有效性
 * @param header 镜像头指针
 * @return true 如果头有效，false 否则
 */
bool ics_nativeaot_user_image_validate_header(
    const struct IcsUserAotImageHeader *header);

bool ics_nativeaot_user_image_validate_header_crc(
    const struct IcsUserAotImageHeader *header,
    bool require_crc);

/**
 * 校验镜像的 CRC32
 * @param header 镜像头指针
 * @return true 如果 CRC32 有效，false 否则
 */
bool ics_nativeaot_user_image_validate_crc(
    const struct IcsUserAotImageHeader *header);

/**
 * 从文件路径加载镜像（从分区读取）
 * @param image_path 镜像文件路径
 * @param out_nativeaot_header 输出已加载镜像头内容（可为 NULL）
 * @return true 如果成功加载并校验，false 否则
 */
bool ics_nativeaot_user_image_load(
    const char *image_path,
    struct IcsUserAotImageHeader *out_nativeaot_header);

int ics_load_firmware_from_path(const char *firmware_path,
                                RomMetaFirmwareInfo_t *fw_info,
                                struct IcsUserAotImageHeader *out_nativeaot_header);

int ics_load_firmware_from_memory(
    uintptr_t storage_address,
    RomMetaFirmwareInfo_t *fw_info,
    struct IcsUserAotImageHeader *out_nativeaot_header,
    bool invalidate_dcache);

int ics_get_firmware_size_from_path(const char *firmware_path,
                                    uint32_t *out_firmware_size);

/**
 * 检查内存中固件的有效性（固件已通过JTAG下载到内存）
 * 依次尝试：
 * 1) NativeAOT 裸包验证
 * 2) 打包（加密）固件验证
 *
 * @param mem_addr 内存中固件的起始地址
 * @param fw_info 输出打包固件信息（如果是打包固件，可传 NULL）
 * @param out_nativeaot_header 输出 NativeAOT 头（如果是裸包固件，可传 NULL）
 * @return 0 成功，-1 失败
 */
int ics_validate_firmware_in_memory(const void *mem_addr,
                                    RomMetaFirmwareInfo_t *fw_info,
                                    struct IcsUserAotImageHeader *out_nativeaot_header);

#endif /* ICS_USER_AOT_IMAGE_READ_H */
