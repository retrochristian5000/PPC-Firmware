#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the actual HFS open/close routines with a mock mounted volume."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

source = (Path(__file__).resolve().parents[1] / "fs/hfs/hfs_fs.c").read_text()
start = source.index("static void\nhfs_files_open(")
end = source.index("/* ( buf len -- actlen ) */", start)
methods = source[start:end]

harness = r'''
#include <assert.h>
#include <stdlib.h>
#include <string.h>
#define HFS_MAX_FLEN 31
#define HFS_CNID_ROOTDIR 2
#define HFS_ISDIR 1
#define RET(v) do { result = (v); return; } while (0)
#define BOOT_WARN(...) ((void)0)
#define BOOT_DIAG(...) ((void)0)
typedef struct { int unused; } hfsvol, hfsdir, hfsfile;
typedef struct { unsigned long blessed; } hfsvolent;
typedef struct {
    int flags;
    char name[32];
    union { struct { char type[5]; } file; } u;
} hfsdirent;
typedef struct {
    enum { FILE, DIR } type;
    union { hfsdir *dir; hfsfile *file; };
} hfscommon;
typedef struct { hfsvol *vol; hfscommon *common; int fd; } hfs_info_t;
static hfsvol volume;
static hfsdir directory;
static hfsfile rom;
static const char *args;
static unsigned long blessing, cwd;
static int result, opened, mounted, dirs, files, item, fail_mount, fail_stat;
static char *my_args_copy(void) {
    char *p = malloc(strlen(args) + 1);
    assert(p);
    return strcpy(p, args);
}
static int my_parent(void) { return 1; }
static int open_ih(int parent) { assert(parent == 1); opened++; return 3; }
static void close_io(int fd) { assert(fd == 3 && opened == 1); opened--; }
static hfsvol *hfs_mount(int fd, int pnum) {
    assert(fd == 3 && pnum == 0);
    if (fail_mount) return NULL;
    mounted++;
    return &volume;
}
static int hfs_umount(hfsvol *v) {
    assert(v == &volume && mounted == 1 && !dirs && !files);
    mounted--;
    return 0;
}
static int hfs_vstat(hfsvol *v, hfsvolent *ent) {
    assert(v == &volume);
    ent->blessed = blessing;
    return fail_stat ? -1 : 0;
}
static int hfs_setcwd(hfsvol *v, unsigned long id) {
    assert(v == &volume);
    if (id != 2 && id != 42) return -1;
    cwd = id;
    return 0;
}
static int hfs_chdir(hfsvol *v, const char *name) {
    assert(v == &volume);
    if (strcmp(name, "System Folder")) return -1;
    cwd = 42;
    return 0;
}
static hfsdir *hfs_opendir(hfsvol *v, const char *name) {
    assert(v == &volume);
    if (strcmp(name, ":")) return NULL;
    item = 0;
    dirs++;
    return &directory;
}
static int hfs_readdir(hfsdir *d, hfsdirent *ent) {
    assert(d == &directory && dirs);
    if (item++ || cwd != 42) return -1;
    ent->flags = 0;
    strcpy(ent->name, "Mac OS ROM");
    strcpy(ent->u.file.type, "tbxi");
    return 0;
}
static int hfs_closedir(hfsdir *d) {
    assert(d == &directory && dirs == 1);
    dirs--;
    return 0;
}
static hfsfile *hfs_open(hfsvol *v, const char *name) {
    assert(v == &volume);
    if (cwd != 42 || strcmp(name, "Mac OS ROM")) return NULL;
    files++;
    return &rom;
}
static int hfs_close(hfsfile *f) {
    assert(f == &rom && files == 1);
    files--;
    return 0;
}
''' + methods + r'''
int main(void) {
    hfs_info_t mi;
    const struct {
        const char *path;
        unsigned long cnid;
        int bad_mount, bad_stat, expected;
    } cases[] = {
        {"\\\\:tbxi", 42, 0, 0, -1},
        {"\\\\:tbxi", 0, 0, 0, 0},
        {"\\\\:tbxi", 99, 0, 0, 0},
        {"\\\\:tbxi", 42, 0, 1, 0},
        {"\\\\:zzzz", 42, 0, 0, 0},
        {"\\\\Missing", 42, 0, 0, 0},
        {"\\System Folder\\Mac OS ROM", 0, 0, 0, -1},
        {"\\System Folder\\Missing", 0, 0, 0, 0},
        {"\\", 0, 0, 0, -1},
        {"\\\\", 42, 0, 0, -1},
        {"", 0, 0, 0, -1},
        {"\\\\:tbxi", 42, 1, 0, 0},
    };
    for (unsigned i = 0; i < sizeof(cases)/sizeof(cases[0]); i++) {
        memset(&mi, 0, sizeof(mi));
        args = cases[i].path;
        blessing = cases[i].cnid;
        fail_mount = cases[i].bad_mount;
        fail_stat = cases[i].bad_stat;
        cwd = 2;
        hfs_files_open(&mi);
        assert(result == cases[i].expected);
        if (result)
            hfs_files_close(&mi);
        assert(!opened && !mounted && !dirs && !files);
    }
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="hfs-blessed-open-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                    str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("HFS blessed open/close cases passed")
