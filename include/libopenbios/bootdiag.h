/* SPDX-License-Identifier: GPL-2.0-or-later */
#ifndef OPENBIOS_BOOTDIAG_H
#define OPENBIOS_BOOTDIAG_H

/* Normal PPC boot milestones; keep hot-path traces separately opt-in. */
#if defined(CONFIG_PPC) && defined(CONFIG_DEBUG_BOOT)
#define BOOT_DIAG(...) do { printk("openbios: boot: " __VA_ARGS__); } while (0)
#else
#define BOOT_DIAG(...) do { } while (0)
#endif

/* Warnings/errors must survive disabling informational boot diagnostics. */
#ifdef CONFIG_PPC
#define BOOT_WARN(...) do { printk("openbios: boot: WARNING: " __VA_ARGS__); } while (0)
#define BOOT_ERROR(...) do { printk("openbios: boot: ERROR: " __VA_ARGS__); } while (0)
#ifdef CONFIG_DEBUG_BOOT_PROBES
#define BOOT_PROBE(...) do { printk("openbios: boot: probe: " __VA_ARGS__); } while (0)
#else
#define BOOT_PROBE(...) do { } while (0)
#endif
#else
#define BOOT_WARN(...) do { } while (0)
#define BOOT_ERROR(...) do { } while (0)
/* Keep legacy probe output outside the PowerPC profiles. */
#define BOOT_PROBE(...) do { printk(__VA_ARGS__); } while (0)
#endif

#endif
