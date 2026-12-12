/*
 *
 *       <bootinfo_load.c>
 *
 *       bootinfo file loader
 *
 *   Copyright (C) 2009 Laurent Vivier (Laurent@vivier.eu)
 *
 *   Original XML parser by Blue Swirl <blauwirbel@gmail.com>
 *
 *   This program is free software; you can redistribute it and/or
 *   modify it under the terms of the GNU General Public License
 *   version 2
 *
 */

#include "config.h"
#include "libopenbios/bootdiag.h"
#include "libopenbios/bindings.h"
#include "libopenbios/bootinfo_load.h"
#include "libopenbios/ofmem.h"
#include "libc/vsprintf.h"

//#define DEBUG_BOOTINFO

#ifdef DEBUG_BOOTINFO
#define DPRINTF(fmt, args...) \
    do { printk("%s: " fmt, __func__ , ##args); } while (0)
#else
#define DPRINTF(fmt, args...) \
    do { } while (0)
#endif

static char *
get_device( const char *path )
{
	size_t i;
	static char buf[1024];

	for (i = 0; i < sizeof(buf) - 1 && path[i] && path[i] != ':'; i++)
		buf[i] = path[i];
	buf[i] = 0;

	return buf;
}

static char *
get_partition(const char *path)
{
    static char buf[1024];
    const char *start, *end;
    size_t len;

    buf[0] = '\0';
    start = strchr(path, ':');
    if (!start)
        return buf;
    start++;
    end = start;
    while (*end >= '0' && *end <= '9')
        end++;
    len = end - start;
    if (*end != ',' || len >= sizeof(buf))
        return buf;
    memcpy(buf, start, len);
    buf[len] = '\0';
    return buf;
}

static char *
get_filename( const char * path , char **dirname)
{
        static char buf[1024];
        char *filename;

        while ( *path && *path != ':' )
                path++;

        if (!*path) {
                *dirname = NULL;
                return NULL;
        }
        path++;

        while ( *path && isdigit(*path) )
                path++;

        if (*path == ',')
                path++;

        strncpy(buf, path, sizeof(buf));
        buf[sizeof(buf) - 1] = 0;

        filename = strrchr(buf, '\\');
        if (filename) {
                *dirname = buf;
                (*filename++) = 0;
        } else {
                *dirname = NULL;
                filename = buf;
        }

        return filename;
}

int
is_bootinfo(char *bootinfo)
{
	return (strncasecmp(bootinfo, "<chrp-boot", 10) ? 0 : -1);
}

int 
bootinfo_load(struct sys_info *info, const char *filename)
{
	// Currently not implemented
	return LOADER_NOT_SUPPORT;
}

/*
  Parse SGML structure like:
  <chrp-boot>
  <description>Debian/GNU Linux Installation on IBM CHRP hardware</description>
  <os-name>Debian/GNU Linux for PowerPC</os-name>
  <boot-script>boot &device;:\install\yaboot</boot-script>
  <icon size=64,64 color-space=3,3,2>

  CHRP system bindings are described at:
  http://playground.sun.com/1275/bindings/chrp/chrp1_7a.ps
*/

/* Count first, then copy into an exactly sized script buffer. */
static int
append_script(char *out, size_t capacity, size_t *used,
              const char *text, size_t len)
{
    if (*used == (size_t)-1 || len > (size_t)-1 - *used - 1)
        return -1;
    if (out) {
        if (*used >= capacity || len >= capacity - *used)
            return -1;
        memcpy(out + *used, text, len);
    }
    *used += len;
    return 0;
}

static int
parse_bootscript(const char *base, size_t size, const char *bootpath,
                 const char *device, const char *partition,
                 const char *directory, const char *filename,
                 char *out, size_t capacity, size_t *used)
{
    char tagbuf[128];
    size_t current, taglen = 0;
    int tag = 0, entity = 0, chrp = 0, script = 0;

    *used = 0;
    for (current = 0; current < size; current++) {
        char c = base[current];

        if (tag || entity) {
            if ((tag && c == '>') || (entity && c == ';')) {
                const char *value = NULL;

                tagbuf[taglen] = '\0';
                if (tag) {
                    tag = 0;
                    if (!strncasecmp(tagbuf, "chrp-boot", 9) &&
                        (!tagbuf[9] || isspace(tagbuf[9]))) {
                        chrp = 1;
                    } else if (chrp &&
                               !strncasecmp(tagbuf, "boot-script", 11) &&
                               (!tagbuf[11] || isspace(tagbuf[11]))) {
                        if (script)
                            return -1;
                        script = 1;
                    } else if (script &&
                               !strcasecmp(tagbuf, "/boot-script")) {
                        if (out)
                            out[*used] = '\0';
                        return 0;
                    } else if (script || !strcasecmp(tagbuf, "/chrp-boot")) {
                        return -1;
                    }
                    continue;
                }

                entity = 0;
                if (!strcasecmp(tagbuf, "lt"))
                    value = "<";
                else if (!strcasecmp(tagbuf, "gt"))
                    value = ">";
                else if (!strcasecmp(tagbuf, "device"))
                    value = device;
                else if (!strcasecmp(tagbuf, "partition"))
                    value = partition;
                else if (!strcasecmp(tagbuf, "directory"))
                    value = directory;
                else if (!strcasecmp(tagbuf, "filename"))
                    value = filename;
                else if (!strcasecmp(tagbuf, "full-path"))
                    value = bootpath;

                if (value) {
                    if (append_script(out, capacity, used, value,
                                      strlen(value)))
                        return -1;
                } else {
                    /* Preserve unknown entities verbatim. */
                    if (append_script(out, capacity, used, "&", 1) ||
                        append_script(out, capacity, used, tagbuf, taglen) ||
                        append_script(out, capacity, used, ";", 1))
                        return -1;
                }
            } else {
                if (c == '<' || (entity && c == '&') ||
                    taglen >= sizeof(tagbuf) - 1)
                    return -1;
                tagbuf[taglen++] = c;
            }
        } else if (c == '<') {
            tag = 1;
            taglen = 0;
        } else if (script && c == '&') {
            entity = 1;
            taglen = 0;
        } else if (script) {
            if (append_script(out, capacity, used, &c, 1))
                return -1;
        }
    }

    return -1;
}

void
bootinfo_init_program(void)
{
    char *base, *tmp, *bootscript;
    const char *device, *partition, *filename, *directory;
    char *path_directory;
    char bootpath[1024];
    int proplen = 0;
    phandle_t chosen;
    cell loadsize;
    size_t size, scriptlen, capacity;

    chosen = find_dev("/chosen");
    tmp = chosen ? get_property(chosen, "bootpath", &proplen) : NULL;
    if (!tmp || proplen <= 0 || (size_t)proplen > sizeof(bootpath) ||
        ((size_t)proplen == sizeof(bootpath) && tmp[proplen - 1])) {
        BOOT_ERROR("CHRP bootinfo: missing or oversized bootpath\n");
        return;
    }
    memcpy(bootpath, tmp, proplen);
    bootpath[(size_t)proplen < sizeof(bootpath) ?
             (size_t)proplen : sizeof(bootpath) - 1] = '\0';

    device = get_device(bootpath);
    partition = get_partition(bootpath);
    filename = get_filename(bootpath, &path_directory);
    directory = path_directory;
    if (!filename)
        filename = "";
    if (!directory)
        directory = "";

    feval("load-base");
    base = (char *)cell2pointer(POP());
    feval("load-size");
    loadsize = POP();

    if (!base || loadsize <= 0) {
        BOOT_ERROR("CHRP bootinfo: empty image\n");
        return;
    }

    /* Mac OS 9 appends a binary payload after the NUL-terminated text. */
    size = strnlen(base, (size_t)loadsize);
    if (size < 10 || !is_bootinfo(base)) {
        BOOT_ERROR("CHRP bootinfo: invalid image (text size=%lu bytes)\n",
                   (unsigned long)size);
        return;
    }

    if (parse_bootscript(base, size, bootpath, device, partition, directory,
                         filename, NULL, 0, &scriptlen)) {
        BOOT_ERROR("CHRP bootinfo: no complete boot-script found (text size=%lu bytes)\n",
                   (unsigned long)size);
        return;
    }

    capacity = scriptlen + 1;
    bootscript = malloc(capacity);
    if (!bootscript) {
        BOOT_ERROR("CHRP bootinfo: cannot allocate %lu bytes for boot script\n",
                   (unsigned long)capacity);
        return;
    }

    if (parse_bootscript(base, size, bootpath, device, partition, directory,
                         filename, bootscript, capacity, &scriptlen)) {
        BOOT_ERROR("CHRP bootinfo: invalid expanded boot script\n");
        free(bootscript);
        return;
    }

    DPRINTF("bootscript: %s\n", bootscript);
    BOOT_DIAG("evaluating CHRP boot script (%lu bytes)\n",
              (unsigned long)scriptlen);
    feval(bootscript);
    BOOT_DIAG("CHRP boot script returned\n");
    free(bootscript);
}
