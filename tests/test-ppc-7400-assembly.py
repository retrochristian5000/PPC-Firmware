#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check firmware callback layout, range arithmetic and vector ordering."""
from pathlib import Path
import re

root = Path(__file__).resolve().parents[1]
source = (root / "arch/ppc/qemu/start.S").read_text()
callback = source.split("GLOBL(of_client_callback):", 1)[1].split(
    "GLOBL(of_rtas_start):", 1)[0]
for width, offset, size in ((4, 8, 160), (8, 48, 352)):
    assert f"#define SAVE_SPACE {size}" in source
    assert size % 16 == 0
    assert offset + 37 * width <= size
assert "PPC_STLU r4, -SAVE_SPACE(r4)" in callback
assert re.search(r"PPC_STL\s+r31,\s+\(STKOFF \+ 36 \* ULONG_SIZE\)\(r1\)", callback)

# Compare the assembly's unsigned half-open range arithmetic with the
# mathematical count, including the last representable address.
for bits in (32, 64):
    mask = (1 << bits) - 1
    points = [0, 1, 31, 32, 33, 63, 64, mask - 32, mask - 1, mask]
    for start in points:
        for stop in points:
            count = 0 if stop <= start else (
                (((stop - 1) & ~31) - (start & ~31)) >> 5) + 1
            expected = 0 if stop <= start else (stop + 31) // 32 - start // 32
            assert count == expected
for name in ("flush_icache_range", "flush_dcache_range"):
    body = source.split(f"_GLOBAL({name}):", 1)[1].split("mtctr", 1)[0]
    for insn in ("cmpld   r4,r3", "cmplw   r4,r3", "blelr",
                 "addi    r4,r4,-1", "andc    r4,r4,r5",
                 "addi    r4,r4,1"):
        assert insn in body, (name, insn)
    assert body.index("blelr") < body.index("andc")

vectors = source.split("/* copy exception vectors */", 1)[1].split(
    "mr r3,r11", 1)[0]
ops = re.findall(r"\b(?:dcbst|icbi|sync|isync)\b", vectors)
assert ops == ["dcbst", "sync", "icbi", "sync", "isync"], ops
trap = source.split("trap_error:", 1)[1].split("mflr", 1)[0]
assert "#if defined(CONFIG_PPC_64BITSUPPORT) || defined(__powerpc64__)" in trap
assert trap.index("mtmsrd") < trap.index("isync") < trap.index("#endif")
print("PPC callback frame, cache range and vector ordering guards passed")
