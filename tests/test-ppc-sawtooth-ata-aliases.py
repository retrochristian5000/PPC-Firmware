#!/usr/bin/env python3
"""Compile actual ATA alias policy against every deterministic discovery order."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "drivers/ide.c").read_text()
start = source.index("static void ide_publish_aliases(")
end = source.index("\n/* Publish one IDENTIFY-confirmed drive", start)
policy = source[start:end]
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
typedef unsigned phandle_t;
typedef uint8_t u8;
typedef uint32_t u32;
#include "ide.h"
struct entry { char key[32], path[64]; };
static struct entry entries[32];
static unsigned count;
static phandle_t find_dev(const char *path)
{
    assert(!strcmp(path, "/aliases"));
    return 1;
}
static char *get_property(phandle_t node, const char *key, void *len)
{
    (void)len;
    assert(node == 1);
    for (unsigned i = 0; i < count; ++i)
        if (!strcmp(entries[i].key, key)) return entries[i].path;
    return NULL;
}
static void set_property(phandle_t node, const char *key, const char *path, size_t len)
{
    assert(node == 1 && len == strlen(path) + 1);
    char *old = get_property(node, key, NULL);
    if (old) {
        strcpy(old, path);
        return;
    }
    assert(count < 32);
    strcpy(entries[count].key, key);
    strcpy(entries[count++].path, path);
}
'''
main = r'''
static void verify(const char *key, const char *expected)
{
    const char *actual = get_property(1, key, NULL);
    assert((!actual && !expected) ||
           (actual && expected && !strcmp(actual, expected)));
}
int main(int argc, char **argv)
{
    assert(argc == 4);
    int mapped = atoi(argv[1]);
    unsigned mask = strtoul(argv[2], NULL, 10);
    unsigned sequence = strtoul(argv[3], NULL, 10);
    const char *names[] = {"optical-master", "optical-slave",
                          "ultra-master", "ultra-slave", "pci-cd", "pci-hd"};
    int order[] = {0, 1, 2, 3, 4, 5};
    /* Factoradic permutation, no randomization. */
    for (int i = 5; i > 0; --i) {
        int j = sequence % (i + 1);
        sequence /= i + 1;
        int t = order[i]; order[i] = order[j]; order[j] = t;
    }
    const char *first_cd = NULL, *first_hd = NULL;
    int number = mapped ? 4 : 0;
    for (int i = 0; i < 6; ++i) {
        int n = order[i];
        if (!(mask & (1U << n))) continue;
        int media = n < 2 || n == 4 ? ide_media_cdrom : ide_media_disk;
        int slot = mapped && n < 4 ? n : -1;
        ide_publish_aliases(names[n], media, mapped, slot);
        if (media == ide_media_cdrom && !first_cd) first_cd = names[n];
        if (media == ide_media_disk && !first_hd) first_hd = names[n];
        if (slot < 0) {
            char alias[32];
            snprintf(alias, sizeof(alias), "ide%d", number++);
            verify(alias, names[n]);
        }
    }
    if (mapped) {
        for (int n = 0; n < 4; ++n) {
            char alias[32];
            const char *expected = mask & (1U << n) ? names[n] : NULL;
            snprintf(alias, sizeof(alias), "ide%d", n);
            verify(alias, expected);
            if (n >= 2) {
                snprintf(alias, sizeof(alias), "ultra%d", n - 2);
                verify(alias, expected);
            }
        }
        first_cd = mask & 1 ? names[0] : mask & 2 ? names[1] :
                   mask & 16 ? names[4] : NULL;
        first_hd = mask & 4 ? names[2] : mask & 8 ? names[3] :
                   mask & 32 ? names[5] : NULL;
    }
    verify("cd", first_cd); verify("cdrom", first_cd);
    verify("hd", first_hd); verify("disk", first_hd);
}
'''
with tempfile.TemporaryDirectory(prefix="sawtooth-ata-") as tmp:
    work = Path(tmp)
    test = work / "test.c"
    test.write_text(harness + policy + main)
    exe = work / "test"
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-I", str(ROOT / "drivers"), str(test), "-o", str(exe)],
                   check=True)
    for mapped in (0, 1):
        for mask in range(64):
            for order in range(6 if mask != 63 else 720):
                subprocess.run([str(exe), str(mapped), str(mask), str(order)],
                               check=True)
    # Exercise the real port-I/O enumerator with a four-channel build setting
    # but only two supplied ports, including an absent primary or secondary.
    # Reject any probe of uninitialized or omitted port addresses.
    begin = source.index("int ob_ide_init(")
    end = source.index("\nvoid ob_ide_quiesce", begin)
    enumerator = source[begin:end]
    port_harness = r"""
#include <assert.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
typedef unsigned phandle_t;
#include "ide.h"
#define IDE_NUM_CHANNELS 4
#define DEV_NAME "ide"
#define DEV_TYPE "ide"
#define CONFIG_PPC 1
#define IDE_DPRINTF(...) do {} while (0)
#define BIND_NODE_METHODS(...) do {} while (0)
#define PUSH(...) do {} while (0)
#define __cpu_to_be32(x) (x)
static int current_channel;
static unsigned probed;
static int expected[2], control[2];
static int macio_has_sawtooth_ata_map(void) { return 0; }
static unsigned char ob_ide_inb(struct ide_channel *c, unsigned p)
{ (void)c; (void)p; return 0; }
static void ob_ide_outb(struct ide_channel *c, unsigned char d, unsigned p)
{ (void)c; (void)d; (void)p; }
static void ob_ide_insw(struct ide_channel *c, unsigned p, unsigned char *a, unsigned n)
{ (void)c; (void)p; (void)a; (void)n; }
static void ob_ide_outsw(struct ide_channel *c, unsigned p, unsigned char *a, unsigned n)
{ (void)c; (void)p; (void)a; (void)n; }
static void ob_ide_probe(struct ide_channel *chan)
{
    unsigned i = chan->io_regs[0] == expected[0] ? 0 : 1;
    assert(expected[i] && control[i] && chan->io_regs[0] == expected[i]);
    assert(chan->io_regs[8] == control[i]);
    assert(!(probed & (1 << i)));
    probed |= 1 << i;
    chan->present = 0; /* controller absent; no nodes to create */
}
static void ob_ide_identify_drives(struct ide_channel *c) { (void)c; assert(0); }
static void fword(const char *s) { (void)s; assert(0); }
static void feval(const char *s) { (void)s; }
static void push_str(const char *s) { (void)s; }
static phandle_t get_cur_dev(void) { return 0; }
static void set_property(phandle_t n, const char *k, const char *v, unsigned l)
{ (void)n; (void)k; (void)v; (void)l; }
static void set_int_property(phandle_t n, const char *k, unsigned v)
{ (void)n; (void)k; (void)v; }
static void ide_publish_drive(struct ide_drive *d, int map, int slot)
{ (void)d; (void)map; (void)slot; assert(0); }
"""
    port_main = r"""
int main(void)
{
    for (unsigned mask = 0; mask < 16; ++mask) {
        expected[0] = mask & 1 ? 0x1f0 : 0;
        control[0] = mask & 2 ? 0x3f6 : 0;
        expected[1] = mask & 4 ? 0x170 : 0;
        control[1] = mask & 8 ? 0x376 : 0;
        probed = 0;
        assert(ob_ide_init("/", expected[0], control[0],
                           expected[1], control[1]) == 0);
        assert(probed == ((mask & 3) == 3 ? 1U : 0U) +
                         ((mask & 12) == 12 ? 2U : 0U));
    }
}
"""
    test.write_text(port_harness + enumerator + port_main)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", "-I", str(ROOT / "drivers"),
                    str(test), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("2,196 ATA presence/discovery-order and 16 bounded port-probe cases passed")
