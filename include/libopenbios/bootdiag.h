/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef OPENBIOS_BOOTDIAG_H
#define OPENBIOS_BOOTDIAG_H

/* Normal PPC boot milestones; keep hot-path traces separately opt-in. */
#if defined(CONFIG_PPC) && defined(CONFIG_DEBUG_BOOT)
#define BOOT_DIAG(...) do { printk("openbios: boot: " __VA_ARGS__); } while (0)
#else
#define BOOT_DIAG(...) do { } while (0)
#endif

#endif
