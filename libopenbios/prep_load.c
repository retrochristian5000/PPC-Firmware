/*
 * PReP boot partition loader
 * Written by Mark Cave-Ayland 2018
 */

#include "config.h"
#include "kernel/kernel.h"
#include "libopenbios/bindings.h"
#include "libopenbios/prep_load.h"
#include "libopenbios/initprogram.h"
#include "libopenbios/sys_info.h"
#include "libopenbios/bootdiag.h"
#include "libc/diskio.h"
extern void flush_icache_range(char *start, char *stop);


/* IBM PReP reference design 2.1, section 10.3.2:
 * the header is always little-endian, independently of the CPU mode.
 */
#define PREP_BLOCK_SIZE 512
#define PREP_IMAGE_MIN  (2 * PREP_BLOCK_SIZE)
#define PREP_FLAG_OF    0x80
#define PREP_FLAG_LE    0x40

static uint32_t
prep_get_le32(const unsigned char *p)
{
    return (uint32_t)p[0] | (uint32_t)p[1] << 8 |
           (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24;
}

int
prep_load(ihandle_t dev)
{
    xt_t size_method = find_ih_method("prep-boot-size", dev);
    ducell partition_size;
    int retval = -1, fd, count;
    uint32_t entry_offset, image_length, size = 0;
    unsigned char header[PREP_BLOCK_SIZE], *image;
    unsigned long loadbase;

    if (!size_method)
        return LOADER_NOT_SUPPORT;
    call_package(size_method, dev);
    partition_size = DPOP();
    if (!partition_size)
        return LOADER_NOT_SUPPORT;

    /* A failed typed load must not leave an earlier image bootable. */
    feval("0 state-valid !");
    feval("0 load-state >ls.entry !");
    feval("0 load-state >ls.file-size !");
    feval("0 load-state >ls.file-type !");
    feval("0 load-state >ls.param !");

    fd = open_ih(dev);
    if (fd == -1)
        return retval;

    if (partition_size < PREP_IMAGE_MIN ||
        seek_io(fd, PREP_BLOCK_SIZE) == -1 ||
        read_io(fd, header, sizeof(header)) != PREP_BLOCK_SIZE)
        goto out;

    entry_offset = prep_get_le32(header);
    image_length = prep_get_le32(header + 4);
    if (image_length < PREP_IMAGE_MIN + 4 ||
        image_length > partition_size ||
        image_length > PPC_BOOT_LOAD_SIZE ||
        entry_offset < PREP_IMAGE_MIN || (entry_offset & 3) ||
        entry_offset > image_length - 4) {
        BOOT_WARN("PReP: invalid entry or image length\n");
        goto out;
    }

    /* Without the OF flag, LE is informational: the bootstrap is responsible
     * for changing modes. An OF client requiring LE needs both a hardware
     * endian transition and an endian-aware client-call interface.
     * Do not enter those instructions using the current BE-only context.
     */
    if ((header[8] & (PREP_FLAG_OF | PREP_FLAG_LE)) ==
        (PREP_FLAG_OF | PREP_FLAG_LE)) {
        BOOT_WARN("PReP: little-endian Open Firmware client requires "
                  "an endian-switching handoff\n");
        goto out;
    }

    fword("load-base");
    loadbase = POP();
    if (loadbase > (ucell)-1 - image_length)
        goto out;
    image = cell2pointer(loadbase);

    if (seek_io(fd, 0) == -1)
        goto out;
    while (size < image_length) {
        uint32_t remaining = image_length - size;
        uint32_t chunk = remaining < PREP_BLOCK_SIZE ?
                         remaining : PREP_BLOCK_SIZE;
        count = read_io(fd, image + size, chunk);
        if (count <= 0 || (uint32_t)count > chunk)
            goto out;
        size += count;
    }

    flush_icache_range((char *)image, (char *)image + image_length);

    PUSH(loadbase + entry_offset);
    feval("load-state >ls.entry !");
    PUSH(image_length);
    feval("load-state >ls.file-size !");
    feval("prep load-state >ls.file-type !");
    retval = 0;

out:
    close_io(fd);
    return retval;
}

int
is_prep(char *addr)
{
    /* PReP bootloaders are executed directly. So we'll say that something is
     * PReP if the loader detected the PReP type sucessfully */
    ucell filetype;
    (void)addr;

    feval("load-state >ls.file-type @");
    filetype = POP();

    return (filetype == 0x13);
}

void
prep_init_program(void)
{
    /* Entry point is already set, just need to setup the context */
    arch_init_program();

    feval("-1 state-valid !");
}
