/****************************************************************************
 * boards/arm/stm32h7/ics-stm32h723zg/include/stm32_gpt_writer.h
 *
 * SPDX-License-Identifier: Apache-2.0
 ****************************************************************************/

#ifndef __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_INCLUDE_STM32_GPT_WRITER_H
#define __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_INCLUDE_STM32_GPT_WRITER_H

/****************************************************************************
 * Included Files
 ****************************************************************************/

#include <nuttx/config.h>
#include <stdint.h>

/****************************************************************************
 * Public Types
 ****************************************************************************/

struct gpt_partition_info_s
{
  const char *name;
  uint64_t size_bytes;
  uint8_t uuid[16];  /* Partition unique UUID, all zeros = auto-generate */
  uint64_t flags;    /* GPT partition attributes (bit 0=system, bit 63=required) */
};

/****************************************************************************
 * Public Function Prototypes
 ****************************************************************************/

#ifdef __cplusplus
extern "C"
{
#endif

int gpt_write_partition_table(FAR const char *devname,
                              uint64_t total_sectors,
                              FAR const struct gpt_partition_info_s *partitions,
                              int num_partitions);

#ifdef __cplusplus
}
#endif

#endif /* __BOARDS_ARM_STM32H7_ICS_STM32H723ZG_INCLUDE_STM32_GPT_WRITER_H */
