#ifndef MPU_READ_H
#define MPU_READ_H

#include <stdint.h>
#include <stdbool.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ARMv7-M 最多支持 16 个 MPU region */
#define MPU_READ_MAX_REGIONS  16

/* AP[2:0] 访问权限枚举值（对应 RASR bits[26:24]） */
#define MPU_AP_NONO  0   /* Privileged: No access  / Unprivileged: No access */
#define MPU_AP_RWNO  1   /* Privileged: RW         / Unprivileged: No access */
#define MPU_AP_RWRO  2   /* Privileged: RW         / Unprivileged: RO        */
#define MPU_AP_RWRW  3   /* Privileged: RW         / Unprivileged: RW        */
#define MPU_AP_RONO  5   /* Privileged: RO         / Unprivileged: No access */
#define MPU_AP_RORO  6   /* Privileged: RO         / Unprivileged: RO        */

/**
 * 单个 MPU region 的解码信息。
 */
typedef struct
{
  uint8_t   region_num;   /* Region 编号（0-based）                          */
  bool      enabled;      /* RASR.ENABLE：region 是否激活                    */
  uintptr_t base;         /* region 基地址（已对齐，来自 RBAR[31:5]）         */
  uint32_t  size;         /* region 大小（字节），0 表示 4 GB 或无效           */
  uint8_t   srd;          /* Subregion Disable 位 [7:0]（每位禁用 1/8 子区）  */
  uint8_t   ap;           /* 访问权限字段 AP[2:0]，见上方 MPU_AP_* 宏         */
  uint8_t   tex;          /* TEX[2:0] 内存类型扩展字段                        */
  bool      cacheable;    /* C bit：可缓存                                   */
  bool      bufferable;   /* B bit：可缓冲（写缓冲）                          */
  bool      shareable;    /* S bit：可共享（多核场景）                         */
  bool      xn;           /* XN bit：Execute Never（禁止取指）                */
  uint32_t  raw_rbar;     /* RBAR 寄存器原始值                               */
  uint32_t  raw_rasr;     /* RASR 寄存器原始值                               */
} mpu_region_info_t;

/**
 * 当前 MPU 全量配置快照。
 */
typedef struct
{
  bool              mpu_enabled;              /* MPU_CTRL.ENABLE                          */
  bool              hfnmiena;                 /* MPU_CTRL.HFNMIENA：HardFault/NMI 期间 MPU 是否生效 */
  bool              privdefena;               /* MPU_CTRL.PRIVDEFENA：特权模式是否使用 Default Map */
  uint8_t           num_regions;              /* 硬件报告的 region 总数（来自 MPU_TYPE）    */
  uint8_t           active_count;             /* 当前已启用（ENABLE=1）的 region 数量      */
  mpu_region_info_t regions[MPU_READ_MAX_REGIONS]; /* 所有 region 的解码信息               */
} mpu_snapshot_t;

/**
 * 从硬件寄存器读取当前 MPU 配置，填充到 @p out。
 *
 * 遍历所有 region，有效被保护的 region 满足 region.enabled == true。
 * 调用接口示例：
 *   mpu_snapshot_t snap;
 *   mpu_read_snapshot(&snap);
 *   for (int i = 0; i < snap.num_regions; i++) {
 *       if (snap.regions[i].enabled) { ... }
 *   }
 *
 * @param out  调用方分配的快照结构体指针，不能为 NULL。
 */
void mpu_read_snapshot(mpu_snapshot_t *out);

/**
 * 启动一个后台监控任务，每 10ms 读取一次 MPU 寄存器并与初始化快照比对。
 *
 * 如果检测到篡改，将调用 mpu_read_on_tamper()；默认实现为空，
 * 可由调用方自行重载为复位、擦除、上报等策略。
 *
 * @return 0 表示成功；负值表示启动失败或已启动。
 */
int mpu_read_monitor_init(void);

/**
 * 暂停 MPU 监控比对。必须在修改 VAC blob MPU region 前调用。
 */
void mpu_read_monitor_suspend(void);

/**
 * 恢复 MPU 监控比对，并重新拍摄基线快照。必须在 VAC blob MPU region 已重新锁之后调用。
 */
void mpu_read_monitor_resume(void);

/**
 * 配置 VAC 加密块的 MPU 保护区域（AP_NONO）。
 * 内部自动调用 mpu_read_monitor_resume()。
 */
int configure_vac_blob_mpu_region(void);

/**
 * 释放 VAC 加密块的 MPU 保护区域。
 * 内部自动调用 mpu_read_monitor_suspend()。
 */
int free_vac_blob_mpu_region(void);

/**
 * MPU 篡改检测钩子。默认弱实现为空函数，调用方可自行覆盖。
 */
void mpu_read_on_tamper(const mpu_snapshot_t *baseline,
                        const mpu_snapshot_t *current);

#ifdef __cplusplus
}
#endif

#endif /* MPU_READ_H */