#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Test shared startup geometry with the actual C preprocessor."""

import pathlib
import subprocess
import tempfile

root = pathlib.Path(__file__).resolve().parents[1]
directory = root / "arch/ppc/qemu"
source = r"""
#include <assert.h>
#include <stdint.h>
#include "boot-layout.h"

int main(void)
{
    assert(BOOT_HASH_SIZE == EXPECTED_HASH);
    assert(BOOT_HASH_RESERVE_HI * 65536u == BOOT_HASH_SIZE);
    for (uint32_t ram = BOOT_MIN_RAM; ram < 0x80000000u;
         ram += BOOT_PAGE_SIZE) {
        uint32_t base = (ram - BOOT_ROM_SIZE - BOOT_HASH_SIZE) &
                        ~(uint32_t)(BOOT_HASH_ALIGN - 1);
        assert(base >= BOOT_EXCEPTION_STACK_SIZE + BOOT_STACK_SIZE +
                       BOOT_CLIENT_STACK_SIZE + BOOT_HEAP_SIZE + 0x4000);
        assert(base + BOOT_HASH_SIZE <= ram - BOOT_ROM_SIZE);
        assert((base - BOOT_EXCEPTION_STACK_SIZE) % 16 == 0);
    }
    return 0;
}
"""
with tempfile.TemporaryDirectory(prefix="ppc-reset-layout-") as tmp:
    binary = pathlib.Path(tmp) / "layout"
    for flags, expected_hash in (
        ([], 65536),
        (["-DCONFIG_PPC_64BITSUPPORT"], 524288),
        (["-D__powerpc64__"], 524288),
    ):
        subprocess.run(
            ["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
             "-x", "c", *flags, "-I", str(directory),
             "-DEXPECTED_HASH=" + str(expected_hash), "-o", str(binary), "-"],
            input=source, text=True, check=True,
        )
        subprocess.run([str(binary)], check=True)

assembly = (directory / "start.S").read_text()
entry = assembly.split("GLOBL(_entry):", 1)[1]
assert entry.index("bl compute_ramsize") < entry.index("/* copy exception vectors */")
assert "BOOT_CONTEXT_SP_OFFSET(r4)" in entry
assert "BOOT_HASH_RESERVE_HI" in entry
assert "GLOBL(early_boot_bad_ram)" in assembly
assert "GLOBL(early_boot_bad_fw_cfg)" in assembly
ofmem = (directory / "ofmem.c").read_text()
assert ofmem.count("(sdr & SDR1_HTABORG_MASK) | (hash & mask)") == 2
print("OpenBIOS reset layout and guard wiring: verified")
