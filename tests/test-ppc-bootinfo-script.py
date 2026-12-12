#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise production CHRP script expansion and bootpath validation."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "libopenbios/bootinfo_load.c").read_text()
helpers = source[source.index("static char *\nget_device("):
                 source.index("int \nbootinfo_load(")]
parser = source[source.index("static int\nappend_script("):]

harness = r'''
#include <assert.h>
#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>

typedef intptr_t cell;
typedef int phandle_t;
static const char *image, *path;
static size_t image_size;
static int path_size, errors, evaluations, live_allocs;
static cell top;
static char evaluated[4096];

static phandle_t find_dev(const char *name)
{
    assert(!strcmp(name, "/chosen"));
    return 1;
}
static char *get_property(phandle_t ph, const char *name, int *len)
{
    assert(ph == 1 && !strcmp(name, "bootpath"));
    *len = path_size;
    return (char *)path;
}
static cell feval(const char *word)
{
    if (!strcmp(word, "load-base"))
        top = (cell)image;
    else if (!strcmp(word, "load-size"))
        top = (cell)image_size;
    else {
        assert(strlen(word) < sizeof(evaluated));
        strcpy(evaluated, word);
        evaluations++;
    }
    return 0;
}
static void *tracked_malloc(size_t len)
{
    void *p = malloc(len);
    if (p)
        live_allocs++;
    return p;
}
static void tracked_free(void *p)
{
    if (p)
        live_allocs--;
    free(p);
}
#define malloc tracked_malloc
#define free tracked_free
#define POP() top
#define cell2pointer(x) ((void *)(x))
#define DPRINTF(...) do {} while (0)
#define BOOT_ERROR(...) do { errors++; } while (0)
#define BOOT_DIAG(...) do {} while (0)
''' + helpers + parser + r'''

static void run(const char *data, size_t len, const char *bootpath,
                int bootpath_len, const char *expected)
{
    image = data;
    image_size = len;
    path = bootpath;
    path_size = bootpath_len;
    evaluations = errors = 0;
    bootinfo_init_program();
    assert(live_allocs == 0);
    if (expected) {
        assert(evaluations == 1 && !errors);
        assert(!strcmp(evaluated, expected));
    } else {
        assert(!evaluations && errors == 1);
    }
}

int main(void)
{
    const char data[] = "<chrp-boot><boot-script>boot &device;:&partition;,"
        "&directory;\\&filename; &lt; &gt; > &device-extra;</boot-script>"
        "</chrp-boot>\0\xff\x01<boot-script>bad</boot-script>";
    const char full[] = "<chrp-boot><boot-script>&full-path; &full-path;"
        "</boot-script></chrp-boot>";
    const char missing[] = "<chrp-boot><boot-script>&directory;|&filename;"
        "</boot-script></chrp-boot>";
    const char incomplete[] = "<chrp-boot><boot-script>&device";
    char longpath[1024], expected[2048], malformed[256];
    const char disk[] = "hd:12,\\System Folder\\Mac OS ROM";

    run(data, sizeof(data), disk, sizeof(disk),
        "boot hd:12,\\System Folder\\Mac OS ROM < > > &device-extra;");
    memset(longpath, 'x', sizeof(longpath) - 1);
    longpath[sizeof(longpath) - 1] = '\0';
    snprintf(expected, sizeof(expected), "%s %s", longpath, longpath);
    run(full, sizeof(full), longpath, sizeof(longpath), expected);
    run(missing, sizeof(missing), "hd", 2, "|");
    run(missing, sizeof(missing), "hd:12,ROM", 9, "|ROM");
    run(incomplete, sizeof(incomplete), disk, sizeof(disk), NULL);
    run(full, sizeof(full), NULL, 0, NULL);
    run(full, sizeof(full), longpath, sizeof(longpath) + 1, NULL);
    run(full, sizeof(full), "", 0, NULL);
    run("x", 1, disk, sizeof(disk), NULL);
    strcpy(malformed, "<chrp-boot><boot-script>&");
    memset(malformed + strlen(malformed), 'a', 128);
    malformed[strlen("<chrp-boot><boot-script>&") + 128] = '\0';
    strcat(malformed, ";</boot-script>");
    run(malformed, strlen(malformed), disk, sizeof(disk), NULL);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="openbios-chrp-") as directory:
    src = Path(directory) / "test.c"
    exe = Path(directory) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-D_POSIX_C_SOURCE=200809L", "-Wall",
                    "-Wextra", "-Wwrite-strings", "-Werror", str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("CHRP boot script expansion and validation passed")
