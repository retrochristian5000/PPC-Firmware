/*
 *   Creation Date: <2010/06/25 20:00:00 mcayland>
 *   Time-stamp: <2010/06/25 20:00:00 mcayland>
 *
 *	<load.c>
 *
 *	C implementation of load
 *
 *   Copyright (C) 2010 Mark Cave-Ayland (mark.cave-ayland@siriusit.co.uk)
 *
 *   This program is free software; you can redistribute it and/or
 *   modify it under the terms of the GNU General Public License
 *   version 2
 *
 */

#include "config.h"
#include "libopenbios/bootdiag.h"
#include "kernel/kernel.h"
#include "libopenbios/bindings.h"
#include "libopenbios/initprogram.h"
#include "libopenbios/sys_info.h"
#include "libopenbios/load.h"

#ifdef CONFIG_LOADER_ELF
#include "libopenbios/elf_load.h"
#endif

#ifdef CONFIG_LOADER_AOUT
#include "libopenbios/aout_load.h"
#endif

#ifdef CONFIG_LOADER_FCODE
#include "libopenbios/fcode_load.h"
#endif

#ifdef CONFIG_LOADER_FORTH
#include "libopenbios/forth_load.h"
#endif

#ifdef CONFIG_LOADER_XCOFF
#include "libopenbios/xcoff_load.h"
#endif

#ifdef CONFIG_LOADER_BOOTCODE
#include "libopenbios/bootcode_load.h"
#endif

#ifdef CONFIG_LOADER_PREP
#include "libopenbios/prep_load.h"
#endif


struct sys_info sys_info;
void *elf_boot_notes = NULL;

/* The loader return code distinguishes a rejected format, not success.
 * Report the size actually returned to Forth without modifying the stack. */
#ifdef CONFIG_PPC
#define REPORT_LOAD_RESULT(name) do { \
    unsigned long reported_size = (unsigned long)GETTOS(); \
    if (!reported_size) \
        BOOT_WARN("%s loader returned zero size\n", name); \
    else \
        BOOT_DIAG("%s loader returned size=0x%lx\n", name, reported_size); \
} while (0)
#else
#define REPORT_LOAD_RESULT(name) do { } while (0)
#endif

/* ( addr -- size ) */

void load(ihandle_t dev)
{
	/* Invoke the loaders on the specified device */
	char *param;

	/* TODO: Currently the internal loader APIs use load-base directly, so
	   drop the address */
	POP();

	/* A PReP partition is typed by its MBR, not its compatibility block. */
#ifdef CONFIG_LOADER_PREP
	if (prep_load(dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("PReP");
            return;
        }
#endif

#ifdef CONFIG_LOADER_ELF

	/* Grab the boot arguments */
	push_str("bootargs");
	push_str("/chosen");
	fword("(find-dev)");
	POP();
	fword("get-package-property");
	POP();
	param = pop_fstr_copy();

	if (elf_load(&sys_info, dev, param, &elf_boot_notes) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("ELF");
            return;
        }
#endif

#ifdef CONFIG_LOADER_AOUT
	if (aout_load(&sys_info, dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("a.out");
            return;
        }
#endif

#ifdef CONFIG_LOADER_FCODE
	if (fcode_load(dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("FCode");
            return;
        }
#endif

#ifdef CONFIG_LOADER_FORTH
	if (forth_load(dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("Forth");
            return;
        }
#endif

#ifdef CONFIG_LOADER_XCOFF
	if (xcoff_load(dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("XCOFF");
            return;
        }
#endif

#ifdef CONFIG_LOADER_BOOTCODE
	/* Check for a "raw" %BOOT bootcode payload */
	if (bootcode_load(dev) != LOADER_NOT_SUPPORT) {
            feval("load-state >ls.file-size @");
            REPORT_LOAD_RESULT("raw %BOOT");
            return;
        }
#endif

        BOOT_WARN("no loader accepted device ihandle=0x%lx\n", (unsigned long)dev);
        /* Didn't load anything, so return zero size */
        PUSH(0);
}
