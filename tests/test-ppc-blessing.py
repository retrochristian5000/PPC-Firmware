#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check blessing resolution and classic HFS failure cleanup."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
classic = (root / "fs/hfs/hfs_fs.c").read_text()
plus = (root / "fs/hfsplus/hfsp_fs.c").read_text()
start = classic.index("static unsigned long\nhfs_fourcc(")
fourcc = classic[start:classic.index("\n}", start) + 2]
start = plus.index("static uint32_t\nhfsp_blessed_cnid(")
helpers = plus[start:plus.index("\nstatic int\nmatch_rom(", start)]
open_start = classic.index("static void\nhfs_files_open(")
open_body = classic[open_start:classic.index("/* ( -- ) */", open_start)]
assert 'goto unmount;' in open_body
assert 'free(path);\n\tRET(0);' in open_body
assert 'hfs_umount(vol);\nclose_fd:\n\tclose_io(fd);' in open_body
assert 'unsigned int words[] = { 3, 0 };' in plus
assert 'status = hfsp_blessed_folder(vol, 0, &file->rec);' in plus
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#define HFSP_FOLDER_THREAD 3
typedef struct { int type; } entry;
typedef struct { entry record; } record;
typedef struct {
    struct { unsigned char finder_info[32]; } vol;
    int catalog;
} volume;
static unsigned lookup, warnings;
static uint32_t be32(uint32_t n)
{
    const unsigned char *p = (const unsigned char *)&n;
    return ((uint32_t)p[0] << 24) | ((uint32_t)p[1] << 16) |
           ((uint32_t)p[2] << 8) | p[3];
}
#define __be32_to_cpu be32
#define BOOT_WARN(...) (++warnings)
#define BOOT_DIAG(...) ((void)0)
static int record_init_cnid(record *r, int *tree, uint32_t id)
{
    (void)tree;
    lookup++;
    r->record.type = id == 42 ? HFSP_FOLDER_THREAD : 4;
    return id == 99;
}
''' + fourcc + helpers + r'''
int main(void)
{
    volume v = {0};
    record r;
    assert(hfs_fourcc("tbxi") == 0x74627869UL);
    assert(hfs_fourcc("chrp") == 0x63687270UL);
    assert(hfsp_blessed_folder(&v, 0, &r));
    assert(lookup == 0 && warnings == 1);
    v.vol.finder_info[3] = 42;
    assert(hfsp_blessed_cnid(&v, 0) == 42);
    assert(!hfsp_blessed_folder(&v, 0, &r));
    v.vol.finder_info[15] = 17;
    assert(hfsp_blessed_cnid(&v, 3) == 17);
    assert(hfsp_blessed_folder(&v, 3, &r));
    v.vol.finder_info[15] = 99;
    assert(hfsp_blessed_folder(&v, 3, &r));
    assert(lookup == 3 && warnings == 3);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="openbios-blessing-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", str(src),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("HFS and HFS+ blessing guards passed")
