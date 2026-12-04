#!/usr/bin/env python3
"""Verify the Sawtooth DEC bridge interrupt map against QEMU's routing."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

src = (Path(__file__).resolve().parents[1] / "drivers/pci.c").read_text()
start = src.index("static void ob_pci_sawtooth_dec_interrupt(")
end = src.index("#elif defined(CONFIG_SPARC64)", start)
callback = src[start:end]

harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
typedef uint32_t u32;
typedef uintptr_t ucell;
#define PCI_INTERRUPT_LINE 0x3c
static struct { u32 irqs[4]; } routing = { { 0x1b, 0x1c, 0x1d, 0x1e } };
static const __typeof__(routing) *const arch = &routing;
static u32 last_addr, last_line;
static unsigned writes;

static void pci_config_write8(u32 addr, unsigned reg, uint8_t val)
{
    assert(reg == PCI_INTERRUPT_LINE);
    last_addr = addr;
    last_line = val;
    ++writes;
}

static int pci_encode_phys_addr(u32 *props, int flags, int space,
                                u32 dev, int reg, uint64_t addr)
{
    assert(flags == 0 && space == 0 && reg == 0 && addr == 0);
    props[0] = dev;
    props[1] = props[2] = 0;
    return 3;
}
''' + callback + r'''

int main(void)
{
    const u32 controller = 0x3456;
    const u32 lines[] = { 0x1c, 0x1d, 0x1e, 0x1b };
    u32 props[7];
    int count;

    /* Two soldered OHCI endpoints behind the same straight-through bridge. */
    for (unsigned slot = 8; slot <= 9; ++slot) {
        u32 addr = (1u << 16) | (slot << 11);

        for (u32 pin = 1; pin <= 4; ++pin) {
            count = 0;
            ob_pci_sawtooth_dec_interrupt(controller, props, &count, addr, pin);
            assert(count == 7 && last_addr == addr);
            assert(last_line == lines[pin - 1]);
            assert(props[0] == addr && props[1] == 0 && props[2] == 0);
            assert(props[3] == pin && props[4] == controller);
            assert(props[5] == last_line && props[6] == 1);
        }
    }

    count = 0;
    ob_pci_sawtooth_dec_interrupt(controller, props, &count, 0x14000, 0);
    ob_pci_sawtooth_dec_interrupt(controller, props, &count, 0x14000, 5);
    assert(count == 0 && writes == 8);
}
'''

with tempfile.TemporaryDirectory(prefix="openbios-sawtooth-irq-") as dirname:
    source = Path(dirname) / "route.c"
    binary = Path(dirname) / "route"
    source.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                         str(source), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

print("Sawtooth DEC interrupt-map entries and PCI interrupt-line writes: passed")
