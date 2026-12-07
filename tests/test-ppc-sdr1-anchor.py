#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check that changing SDR1 does not relocate OpenBIOS boot allocations."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

directory = Path(__file__).resolve().parents[1] / "arch/ppc/qemu"
source = (directory / "ofmem.c").read_text()
context = (directory / "context.c").read_text()
startup = (directory / "start.S").read_text()
start = source.index("static inline unsigned long\nget_hash_base(void)")
end = source.index("static inline unsigned long\nget_rom_base(void)")
helpers = source[start:end].replace(
    'asm volatile("mfsprg0 %0" : "=r"(base));', "base = fake_sprg0;")
assert "base = fake_sprg0;" in helpers
start = source.index("static unsigned long\nget_ram_top(void)")
end = source.index("static inline size_t ALIGN_SIZE", start)
helpers += source[start:end]

assert startup.index("mtsprg0\tr1") < startup.index("bl\tBRANCH_LABEL(setup_mmu)")
assert source.index("mtmsr(mfmsr() | MSR_IR | MSR_DR)") < source.index(
    "firmware_hash_base = hash_base;")
assert "ctx->sp = ofmem_arch_get_heap_top() +" in context
assert "BOOT_CLIENT_STACK_SIZE - BOOT_CLIENT_LINKAGE_SIZE" in context
assert source.count("get_boot_hash_base() + HASH_SIZE - get_ram_top()") == 3
assert "get_hash_base() + (hash1 << 6)" in source

harness = r'''
#include <assert.h>
#include "boot-layout.h"
#define MSR_DR 0x10UL
#define SDR1_HTABORG_MASK 0xffff0000UL
#define OFMEM_SIZE BOOT_HEAP_SIZE
static unsigned long fake_sdr1, fake_sprg0, fake_msr;
static unsigned long mfsdr1(void) { return fake_sdr1; }
static unsigned long mfmsr(void) { return fake_msr; }
''' + helpers + r'''

int main(void)
{
    const unsigned long boot = 0x07e00000UL;
    const unsigned long heap = boot - BOOT_EXCEPTION_STACK_SIZE -
                               BOOT_STACK_SIZE - BOOT_CLIENT_STACK_SIZE;
    fake_sprg0 = boot;
    fake_sdr1 = boot | 7;
    assert(get_hash_base() == boot);
    assert(get_boot_hash_base() == boot);
    assert(get_heap_top() == heap);
    assert(get_ram_top() == heap - BOOT_HEAP_SIZE);

    firmware_hash_base = boot;
    fake_msr = MSR_DR;
    fake_sdr1 = 0x02000000UL | 3;
    assert(get_hash_base() == 0x02000000UL);
    assert(get_boot_hash_base() == boot);
    assert(get_heap_top() == heap);
    assert(get_ram_top() == heap - BOOT_HEAP_SIZE);
    assert(heap + BOOT_CLIENT_STACK_SIZE - BOOT_CLIENT_LINKAGE_SIZE ==
           boot - BOOT_EXCEPTION_STACK_SIZE - BOOT_STACK_SIZE -
           BOOT_CLIENT_LINKAGE_SIZE);

    /* Translated calls do not depend on the exception stack register. */
    fake_sprg0 = 0;
    assert(get_heap_top() == heap);

    /* Real-mode firmware handlers retain their existing SPRG0 contract. */
    fake_sprg0 = boot;
    fake_msr = 0;
    assert(get_boot_hash_base() == boot);
    assert(get_heap_top() == heap);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="ppc-sdr1-anchor-") as temp:
    c = Path(temp) / "anchor.c"
    exe = Path(temp) / "anchor"
    c.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    for flags in ([], ["-DCONFIG_PPC_64BITSUPPORT"], ["-D__powerpc64__"]):
        subprocess.run(cc + ["-std=c99", "-Wall", "-Wextra", "-Werror",
                             "-I", str(directory)] + flags +
                       [str(c), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

print("PPC SDR1 boot allocation anchor: passed")
