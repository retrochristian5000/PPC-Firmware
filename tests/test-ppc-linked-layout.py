#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Link minimal PPC ROM fixtures and inspect actual big-endian ELF headers."""

import os
from pathlib import Path
import shlex
import struct
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
fixture = """
.section .text.vectors,"ax"
.globl __vectors
__vectors:
.org 0x100
.globl __reset_vector
__reset_vector:
b _entry
.org 0x1800
.globl __vectors_end
__vectors_end:
.globl _entry
_entry:
blr
.section .text,"ax"
blr
.section .rodata,"a"
.long 0x12345678
.section .eh_frame,"a"
.long 0
.section .data.dict,"aw"
.space 0x60000
.section .data,"aw"
.long 0x87654321
.section .bss,"aw",@nobits
.space 4096
.section .romentry,"ax"
bl _entry
"""

def check_elf(image, bits):
    data = image.read_bytes()
    assert data[:6] == b"\x7fELF" + bytes([1 if bits == 32 else 2, 2])
    if bits == 32:
        header = struct.unpack_from(">HHIIIIIHHHHHH", data, 16)
        fmt = ">IIIIIIII"
    else:
        header = struct.unpack_from(">HHIQQQIHHHHHH", data, 16)
        fmt = ">IIQQQQQQ"
    assert header[3] == 0xfff00100
    phoff, phentsize, phnum = header[4], header[8], header[9]
    loads = []
    for i in range(phnum):
        ph = struct.unpack_from(fmt, data, phoff + i * phentsize)
        if bits == 32:
            typ, off, va, pa, filesz, memsz, flags, align = ph
        else:
            typ, flags, off, va, pa, filesz, memsz, align = ph
        if typ != 1:
            continue
        assert va == pa
        assert 0 < filesz <= memsz and off + filesz <= len(data)
        assert 0xfff00000 <= va < va + memsz <= 0x100000000
        assert va + memsz <= 0xfff04000 or va >= 0xfff08000
        assert flags in (4, 5, 6)
        loads.append((va, filesz, memsz, flags))
    assert len(loads) == (5 if bits == 32 else 6)
    assert loads[0][0] == 0xfff00000 and loads[0][1] >= 0x104
    assert loads[0][3] == 5
    assert loads[-1] == (0xfffffffc, 4, 4, 5)
    assert any(flags == 6 and memsz > filesz
               for _, filesz, memsz, flags in loads)
    assert all(a[0] + a[2] <= b[0] for a, b in zip(loads, loads[1:]))
    if bits == 64:
        assert loads[1] == (0xfff08000, 0x60000, 0x60000, 6)

with tempfile.TemporaryDirectory(prefix="ppc-linked-layout-") as tmp:
    d = Path(tmp)
    for bits, arch, target in ((32, "ppc", "powerpc-none-elf"),
                               (64, "ppc64", "powerpc64-none-elf")):
        script = root / "arch" / arch / "qemu/ldscript"
        src, obj, elf = (d / name for name in ("rom.S", "rom.o", "rom.elf"))
        for name, asm, error in (
            ("normal", fixture, None),
            ("misplaced entry", fixture.replace(".org 0x100", ".org 0x104"),
             "reset entry misplaced"),
            ("NVRAM overlap", fixture.replace(".org 0x1800", ".org 0x4000"),
             "exception vectors overlap NVRAM"),
            ("oversized payload", fixture.replace(".space 4096", ".space 0x100000"),
             "payload overlaps hard reset vector"),
            ("oversized reset", fixture + "\nnop\n",
             "hard reset vector must contain exactly one instruction"),
        ):
            src.write_text(asm)
            subprocess.run(shlex.split(os.environ.get("CLANG", "clang")) +
                           ["-target", target, "-c", str(src), "-o", str(obj)],
                           check=True)
            result = subprocess.run(shlex.split(os.environ.get("LD_LLD", "ld.lld")) +
                                    ["-T", str(script), "-o", str(elf), str(obj)],
                                    capture_output=True, text=True)
            if error:
                assert result.returncode and error in result.stderr, result.stderr
            else:
                assert result.returncode == 0, result.stderr
                check_elf(elf, bits)
            print(f"PPC{bits} {name}: passed")
