#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise the firmware's G4-specific BAT/TLB reset sequence."""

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
start = source.index("static void reset_g4_boot_mmu(void)")
end = source.index("\n}", start) + 2
helper = source[start:end]
setup = source[source.index("void\nsetup_mmu("):]
assert setup.index("reset_g4_boot_mmu();") < setup.index("mtsdr1(")
assert setup.index("reset_g4_boot_mmu();") < setup.index("copy_rom_shadow(")
assert setup.index("reset_g4_boot_mmu();") < setup.index("mtmsr(mfmsr() | MSR_IR | MSR_DR)")

defines = "\n".join(re.findall(r"^#define (?:S_[ID]BAT[0-7]U|HID0_74XX_HIGH_BAT_EN)\s+(?:0x[0-9a-f]+UL|\d+)", processor, re.M))
assert len(defines.splitlines()) == 17
stub = helper
for asm, simulated in (
    ('asm volatile("mfspr %0, 1008" : "=r" (hid0));', "hid0 = read_hid0();"),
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
static unsigned pvr, phase, writes, invalidations, hid_reads;
static unsigned expected_writes, expected_hid_reads;
static unsigned long hid0_value;
static unsigned upper[16], lower[16];
static unsigned mfpvr(void) { return pvr; }
static unsigned long read_hid0(void)
{
    assert(expected_hid_reads == 1 && phase == 0);
    ++hid_reads;
    return hid0_value;
}
static void event(unsigned n)
{
    assert(n == phase + 1);
    if (n == 2)
        assert(writes == expected_writes);
    if (n == 3)
        assert(invalidations == 64);
    phase = n;
}
static void mtspr(unsigned spr, unsigned long value)
{
    assert(phase == 1 && writes < expected_writes && value == 0);
    unsigned expected_spr = writes < 8 ? 528 + writes * 2
                                       : 560 + (writes - 8) * 2;
    assert(spr == expected_spr);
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
        0x80000100, 0x80000201,
        0x80010100, 0x80020100, 0x80030100, 0x80040100, 0x80040010,
        0x00080200, 0x00390202, 0x004e0000,
    };
    for (unsigned i = 0; i < sizeof(versions) / sizeof(versions[0]); i++) {
        for (unsigned enabled = 0; enabled < 2; enabled++) {
            pvr = versions[i];
            phase = writes = invalidations = hid_reads = 0;
            /* On early G4 the same HID0 bit has a different meaning. */
            hid0_value = enabled ? HID0_74XX_HIGH_BAT_EN : 0;
            expected_hid_reads = (i >= 5 && i < 10);
            expected_writes = i < 10 ? 8 : 0;
            if (expected_hid_reads && enabled)
                expected_writes = 16;
            for (unsigned j = 0; j < 16; j++) {
                upper[j] = 0xfff00003;
                lower[j] = 0x10000002;
            }
            reset_g4_boot_mmu();
            assert(phase == (expected_writes ? 3 : 0));
            assert(writes == expected_writes);
            assert(hid_reads == expected_hid_reads);
            assert(invalidations == (expected_writes ? 64 : 0));
            for (unsigned j = 0; j < 16; j++) {
                assert(upper[j] == (j < expected_writes ? 0 : 0xfff00003));
                assert(lower[j] == 0x10000002);
            }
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
print("G4 boot BAT and TLB reset sequence: 26 family/mode checks passed")
