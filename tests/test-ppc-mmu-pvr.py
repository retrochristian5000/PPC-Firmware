#!/usr/bin/env python3
"""Compile the actual PVR classifier with a stubbed processor register."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "arch/ppc/qemu/ofmem.c").read_text()
start = source.index("static int is_ppc64(void)")
end = source.index("\n}", start) + 2
classifier = source[start:end]
harness = """
#include <assert.h>
static unsigned int pvr;
static unsigned int mfpvr(void) { return pvr; }
""" + classifier + """
int main(void)
{
    const unsigned int ppc32[] = {
        0x00040100, 0x00090204, 0x000a0101, 0x00080202,
        0x10080201, 0x70000100, 0x70000203, 0x70020102,
        0x000c0209, 0x800c1104, 0x80000201, 0x80010100,
        0x80020100, 0x80030100, 0x80040000
    };
    const unsigned int ppc64[] = {
        0x00350000, 0x00390202, 0x00391100, 0x003c0301
    };
    unsigned int i;
    for (i = 0; i < sizeof(ppc32) / sizeof(ppc32[0]); i++) {
        pvr = ppc32[i];
        assert(is_ppc64() == 0);
    }
    for (i = 0; i < sizeof(ppc64) / sizeof(ppc64[0]); i++) {
        pvr = ppc64[i];
        assert(is_ppc64() == 1);
    }
    return 0;
}
"""
with tempfile.TemporaryDirectory() as directory:
    c = Path(directory) / "pvr.c"
    exe = Path(directory) / "pvr"
    c.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror",
                    "-DCONFIG_PPC_64BITSUPPORT", str(c), "-o", str(exe)],
                   check=True)
    subprocess.run([str(exe)], check=True)
print("PPC mixed-width PVR classification passed")
