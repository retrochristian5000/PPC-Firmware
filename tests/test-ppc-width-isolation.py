#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that PPC32/PPC64 MMU dispatch follows the selected firmware profile."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

directory = Path(__file__).resolve().parents[1] / "arch/ppc/qemu"
source = (directory / "ofmem.c").read_text()
asm = (directory / "start.S").read_text()
init = (directory / "init.c").read_text()

start = source.index("static int is_ppc64(void)")
end = source.index("\nvoid\ndsi_exception", start)
dispatch = source[start:end]
strict = asm.split("#elif defined(CONFIG_PPC32_BE)", 1)[1].split("#endif", 1)[0]
allowed = {int(x, 16) for x in re.findall(r"cmplwi\s+r3,0x([0-9a-f]+)", strict)}
defs = {int(x, 16) >> 16 for x in re.findall(r"\.iu_version = (0x[0-9a-fA-F]+)", init)}
bridge64 = {0x0035, 0x0039, 0x003c}
assert allowed == defs - bridge64
assert not allowed & bridge64
assert strict.index("early_boot_bad_cpu") < strict.index("mtmsr")
assert asm.index("early_boot_bad_cpu") < asm.index("bl compute_ramsize")
assert source.count("unsigned long sdr;") == 2
assert "unsigned long j = (unsigned long)i << 28;" in source

harness = r'''
#include <assert.h>
#include <stdint.h>
typedef unsigned long phys_addr_t;
typedef unsigned long ucell;
static unsigned pvr, mapped, unmapped;
static unsigned __attribute__((unused)) mfpvr(void) { return pvr; }
#ifndef __powerpc64__
static void hash_page_32(unsigned long ea, phys_addr_t pa, ucell mode)
{ assert(ea == 1 && pa == 2 && mode == 3); mapped = 32; }
static void unhash_page_32(unsigned long ea)
{ assert(ea == 1); unmapped = 32; }
#endif
#if defined(__powerpc64__) || defined(CONFIG_PPC_64BITSUPPORT)
static void hash_page_64(unsigned long ea, phys_addr_t pa, ucell mode)
{ assert(ea == 1 && pa == 2 && mode == 3); mapped = 64; }
static void unhash_page_64(unsigned long ea)
{ assert(ea == 1); unmapped = 64; }
#endif
''' + dispatch + r'''
int main(void)
{
    const unsigned pvrs[] = {0x000c0209, 0x800c1104, 0x80000101,
                             0x00080202, 0x00350000, 0x00390202,
                             0x003c0301};
    for (unsigned i = 0; i < sizeof(pvrs)/sizeof(pvrs[0]); i++) {
        pvr = pvrs[i];
#ifdef __powerpc64__
        unsigned expected = 64;
#elif defined(CONFIG_PPC_64BITSUPPORT)
        unsigned expected = i >= 4 ? 64 : 32;
#else
        unsigned expected = 32;
#endif
        assert(is_ppc64() == (expected == 64));
        hash_page(1, 2, 3);
        unhash_page(1);
        assert(mapped == expected && unmapped == expected);
    }
    for (unsigned i = 0; i < 16; i++) {
        unsigned long j = (unsigned long)i << 28;
        assert((j >> 28) == i);
    }
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="ppc-width-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    for flags in (["-DCONFIG_PPC32_BE"], ["-DCONFIG_PPC_64BITSUPPORT"],
                  ["-D__powerpc64__"]):
        subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                       ["-std=c99", "-Wall", "-Wextra", "-Werror"] + flags +
                       [str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
print("PPC firmware width dispatch and strict PVR guards passed")
