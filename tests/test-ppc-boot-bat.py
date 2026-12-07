#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the firmware's MPC7400/7410 BAT/TLB reset sequence."""

import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
directory = root / "arch/ppc/qemu"
source = (directory / "ofmem.c").read_text()
processor = (root / "include/arch/ppc/processor.h").read_text()
start = source.index("static void reset_7400_boot_mmu(void)")
end = source.index("\n}", start) + 2
helper = source[start:end]
setup = source[source.index("void\nsetup_mmu("):]
assert setup.index("reset_7400_boot_mmu();") < setup.index("mtsdr1(")
assert setup.index("reset_7400_boot_mmu();") < setup.index("copy_rom_shadow(")
assert setup.index("reset_7400_boot_mmu();") < setup.index("mtmsr(mfmsr() | MSR_IR | MSR_DR)")

defines = "\n".join(re.findall(r"^#define S_[ID]BAT[0-3]U\s+\d+", processor, re.M))
assert len(defines.splitlines()) == 8
stub = helper
for asm, simulated in (
    ('asm volatile("sync" ::: "memory");', "event(1);"),
    ('asm volatile("sync; isync" ::: "memory");', "event(2);"),
    ('asm volatile("tlbie %0" :: "r" (ea) : "memory");', "invalidate(ea);"),
    ('asm volatile("sync; tlbsync; sync; isync" ::: "memory");', "event(3);"),
):
    assert stub.count(asm) == 1
    stub = stub.replace(asm, simulated)
assert "asm volatile" not in stub

harness = r'''
#include <assert.h>
#include "boot-layout.h"
''' + defines + r'''
static unsigned pvr, phase, writes, invalidations;
static unsigned upper[8], lower[8];
static unsigned mfpvr(void) { return pvr; }
static void event(unsigned n)
{
    assert(n == phase + 1);
    if (n == 2)
        assert(writes == 8);
    if (n == 3)
        assert(invalidations == 64);
    phase = n;
}
static void mtspr(unsigned spr, unsigned long value)
{
    assert(phase == 1 && spr == 528 + writes * 2 && value == 0);
    upper[writes++] = value;
}
static void invalidate(unsigned long ea)
{
    assert(phase == 2 && ea == invalidations * BOOT_PAGE_SIZE);
    invalidations++;
}
''' + stub + r'''
int main(void)
{
    const unsigned versions[] = {
        0x000c0209, 0x000c0100, 0x800c1104,
        0x00080200, 0x80000200, 0x00390202, 0x004e0000,
    };
    for (unsigned i = 0; i < sizeof(versions) / sizeof(versions[0]); i++) {
        pvr = versions[i];
        phase = writes = invalidations = 0;
        for (unsigned j = 0; j < 8; j++) {
            upper[j] = 0xfff00003;
            lower[j] = 0x10000002;
        }
        reset_7400_boot_mmu();
        assert(phase == (i < 3 ? 3 : 0));
        assert(writes == (i < 3 ? 8 : 0));
        assert(invalidations == (i < 3 ? 64 : 0));
        for (unsigned j = 0; j < 8; j++) {
            assert(upper[j] == (i < 3 ? 0 : 0xfff00003));
            assert(lower[j] == 0x10000002);
        }
    }
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="ppc-boot-bat-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror",
                    "-I", str(directory), str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("PPC7400/7410 boot BAT and TLB reset sequence: passed")
