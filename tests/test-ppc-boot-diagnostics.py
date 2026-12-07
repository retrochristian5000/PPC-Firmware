#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Check default PPC boot diagnostics and the disabled macro path."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile
import xml.etree.ElementTree as ET

root = Path(__file__).resolve().parents[1]
for arch in ("ppc", "ppc64"):
    config = root / "config/examples" / (arch + "_config.xml")
    options = {e.attrib["name"]: e.attrib["value"]
               for e in ET.fromstring("<config>" + config.read_text() +
                                      "</config>").findall("option")}
    assert options["CONFIG_DEBUG_BOOT"] == "true"
    for name in ("CONFIG_DEBUG_INTERPRETER", "CONFIG_DEBUG_OFMEM",
                 "CONFIG_DEBUG_PCI", "CONFIG_DEBUG_IDE"):
        assert options[name] == "false"
context = (root / "arch/ppc/qemu/context.c").read_text()
start = context.index("unsigned int start_elf(void)")
body = context[start:]
assert body.index('BOOT_DIAG("enter client') < body.index("ctx = switch_to(")
assert body.index("ctx = switch_to(") < body.index('BOOT_DIAG("client returned')
loader = (root / "libopenbios/initprogram.c").read_text()
assert 'BOOT_DIAG("loader: CHRP bootinfo' in loader
assert 'BOOT_DIAG("loader: raw %%BOOT' in loader

harness = r'''
#include <assert.h>
#include <stdarg.h>
#include <stdio.h>
#include <string.h>
static int calls, evaluations;
static char message[128];
int printk(const char *fmt, ...)
{
    va_list ap;
    va_start(ap, fmt);
    int n = vsnprintf(message, sizeof(message), fmt, ap);
    va_end(ap);
    ++calls;
    return n;
}
#include "libopenbios/bootdiag.h"
int main(void)
{
    BOOT_DIAG("loader: raw %%BOOT at %lx\n", (unsigned long)++evaluations);
#if defined(CONFIG_PPC) && defined(CONFIG_DEBUG_BOOT)
    assert(calls == 1 && evaluations == 1);
    assert(!strcmp(message, "openbios: boot: loader: raw %BOOT at 1\n"));
#else
    assert(calls == 0 && evaluations == 0);
#endif
    return 0;
}
'''
with tempfile.TemporaryDirectory() as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    for flags in ([], ["-DCONFIG_PPC"], ["-DCONFIG_DEBUG_BOOT"],
                  ["-DCONFIG_PPC", "-DCONFIG_DEBUG_BOOT"]):
        subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                       ["-std=c99", "-Wall", "-Wextra", "-Werror",
                        "-I", str(root / "include")] + flags +
                       [str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)
print("PPC default boot diagnostics passed")
