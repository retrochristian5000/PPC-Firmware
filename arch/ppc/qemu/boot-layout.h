/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef PPC_QEMU_BOOT_LAYOUT_H
#define PPC_QEMU_BOOT_LAYOUT_H

/* Shared by reset assembly and OFMEM before address translation. */
#define BOOT_ROM_SIZE       0x00100000
#define BOOT_HASH_ALIGN     0x00100000
#if defined(__powerpc64__) || defined(CONFIG_PPC_64BITSUPPORT)
#define BOOT_HASH_BITS      18
#else
#define BOOT_HASH_BITS      15
#endif
#define BOOT_HASH_SIZE      (2 << BOOT_HASH_BITS)
#define BOOT_HASH_RESERVE_HI (BOOT_HASH_SIZE >> 16)
#define BOOT_EXCEPTION_STACK_SIZE 32768
#define BOOT_STACK_SIZE      65536
#define BOOT_CLIENT_STACK_SIZE 65536
#define BOOT_HEAP_SIZE       0x00180000
/* Minimum for the ROM, aligned hash table, stacks, heap and low vectors. */
#define BOOT_MIN_RAM         0x00400000
#define BOOT_PAGE_SIZE       4096

#ifdef __powerpc64__
#define BOOT_CONTEXT_SP_OFFSET 48
#define BOOT_CLIENT_LINKAGE_SIZE 112
#else
#define BOOT_CONTEXT_SP_OFFSET 8
#define BOOT_CLIENT_LINKAGE_SIZE 32
#endif

#endif
