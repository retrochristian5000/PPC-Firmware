#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test the actual PROM-copy routine with guarded source and cache operations."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
directory = root / "arch/ppc/qemu"
source = (directory / "ofmem.c").read_text()
start = source.index("static void copy_rom_shadow(")
end = source.index("\n}", start) + 2
helper = source[start:end]
setup = source[source.index("void\nsetup_mmu("):]
assert setup.index("copy_rom_shadow(") < setup.index("patch_rfi();")
assert setup.index("copy_rom_shadow(") < setup.index("mtmsr(mfmsr() | MSR_IR | MSR_DR)")
for arch in ("ppc", "ppc64"):
    script = (root / "arch" / arch / "qemu/ldscript").read_text()
    for symbol in ("__rom_vectors_end", "__rom_text_start", "__rom_text_end",
                   "_bss", "_ebss"):
        assert symbol + " = .;" in script
    assert "OpenBIOS BSS outside firmware payload" in script

harness = r'''
#include <assert.h>
#include <stddef.h>
#include <string.h>
#include "boot-layout.h"
#define OF_CODE_SIZE BOOT_ROM_SIZE
#define OF_NVRAM_OFFSET 0x4000UL
#define OF_NVRAM_SIZE 0x4000UL
static unsigned char rom[OF_CODE_SIZE], shadow[OF_CODE_SIZE + 2];
static size_t bs, be, ranges[3][2];
static unsigned calls;
static void *checked_copy(void *d, const void *s, size_t n)
{
    size_t off = (const unsigned char *)s - rom;
    assert(off + n <= OF_CODE_SIZE);
    assert(off + n <= OF_NVRAM_OFFSET ||
           off >= OF_NVRAM_OFFSET + OF_NVRAM_SIZE);
    assert(off + n <= bs || off >= be);
    return memcpy(d, s, n);
}
static void flush_icache_range(char *start, char *stop)
{
    assert(calls < 3);
    ranges[calls][0] = (unsigned char *)start - (shadow + 1);
    ranges[calls++][1] = (unsigned char *)stop - (shadow + 1);
}
#define memcpy checked_copy
''' + helper + r'''
#undef memcpy
int main(void)
{
    static const size_t cases[][2] = {
        {0x8000, 0x8000}, {0x50000, 0x60000},
        {0x90000, 0xffffc}, {0xffffc, 0xffffc},
    };
    for (size_t i = 0; i < sizeof(rom); i++)
        rom[i] = (unsigned char)(i % 251 + 1);
    for (size_t j = 0; j < sizeof(cases) / sizeof(cases[0]); j++) {
        size_t text_end;
        bs = cases[j][0];
        be = cases[j][1];
        text_end = bs == 0x8000 ? 0x8000 : 0x9000;
        calls = 0;
        memset(shadow, 0xa5, sizeof(shadow));
        copy_rom_shadow((char *)shadow + 1, (const char *)rom,
                        bs, be, 0x2504, 0x8000, text_end);
        assert(calls == 3);
        assert(ranges[0][0] == 0 && ranges[0][1] == 0x2504);
        assert(ranges[1][0] == 0x8000 && ranges[1][1] == text_end);
        assert(ranges[2][0] == 0xffffc && ranges[2][1] == 0x100000);
        for (size_t i = 0; i < sizeof(rom); i++) {
            unsigned char expected =
                ((i >= 0x4000 && i < 0x8000) || (i >= bs && i < be))
                ? 0 : rom[i];
            assert(shadow[i + 1] == expected);
        }
        assert(shadow[0] == 0xa5 && shadow[sizeof(shadow) - 1] == 0xa5);
    }
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="ppc-rom-shadow-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", "-I",
                    str(directory), str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("PPC ROM shadow copy, BSS clearing and cache ranges: passed")
