#ifndef ICS_NET_H
#define ICS_NET_H

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

int GetIntrefaceIndex(const char *ifname);

int GetMacAddress(const char *ifname, uint8_t *mac);

int GetIpV6Address(const char *ifname, uint8_t *ip);

int SetIpV6Address(const char *ifname, const uint8_t *ip);

int SetIpV6Gateway(const char *ifname, const uint8_t *gateway);

int SetIpV6Netmask(const char *ifname, const uint8_t *netmask);

int SetIpV4Address(const char *ifname, const uint8_t *ip);

int SetIpV4Gateway(const char *ifname, const uint8_t *gateway);

int SetIpV4Netmask(const char *ifname, const uint8_t *netmask);

int IfUp(const char *ifname);

#ifdef __cplusplus
}
#endif

#endif