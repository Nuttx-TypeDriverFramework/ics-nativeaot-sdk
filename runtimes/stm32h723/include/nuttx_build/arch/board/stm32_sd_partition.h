/****************************************************************************
 * boards/arm/stm32h7/ics-stm32h723zg/src/stm32_sd_partition.h
 *
 * SPDX-License-Identifier: Apache-2.0
 ****************************************************************************/

#ifndef __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_SRC_STM32_SD_PARTITION_H
#define __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_SRC_STM32_SD_PARTITION_H

#include <nuttx/config.h>

#include <stddef.h>

/* Returns:
 *   0  - Partitions already existed, data partition content preserved.
 *   1  - GPT was newly created; caller should format the data partition.
 *  <0  - Error.
 */

int stm32_sd_setup_partitions(int sdio_minor,
                              char *datapart,
                              size_t datapart_len);

#endif /* __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_SRC_STM32_SD_PARTITION_H */
