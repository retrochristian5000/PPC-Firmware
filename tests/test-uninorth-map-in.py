#!/usr/bin/env python3
"""Exercise production relocatable BAR resolution across UniNorth roots."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = (root / "drivers/pci.c").read_text()
header = (root / "include/arch/ppc/pci.h").read_text()

def extract(source, name):
    start = source.index(name)
    end = source.index("\n}", start) + 2
    return source[start:end]

defines = "\n".join(line for line in src.splitlines()
                    if line.startswith(("#define OB_PCI_CFG_", "#define IS_NOT_RELOCATABLE")))
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stddef.h>
#include "drivers/pci.h"
typedef uint32_t u32;
typedef uint32_t ucell;
typedef uint32_t phandle_t;
#define CONFIG_PPC 1
#if __BYTE_ORDER__ == __ORDER_LITTLE_ENDIAN__
#define __be32_to_cpu(x) __builtin_bswap32(x)
#else
#define __be32_to_cpu(x) (x)
#endif
''' + defines + r'''
static const pci_arch_t main_root = { .cfg_addr = 0xf2800000,
                                     .cfg_data = 0xf2c00000 };
const pci_arch_t *arch = &main_root;
static unsigned long last_addr, last_data;
static uint32_t last_selector, response;
static unsigned reads, writes;
static void out_le32(unsigned *addr, uint32_t val)
{
    ++writes;
    last_addr = (uintptr_t)addr;
    last_selector = val;
}
static uint32_t in_le32(unsigned *addr)
{
    ++reads;
    last_data = (uintptr_t)addr;
    return response;
}
#define PCI_ADDR(bus, dev, fn) (0x80000000U | ((bus) << 16) | ((dev) << 11) | ((fn) << 8))
#define PCI_BUS(dev) ((uint8_t)((dev) >> 16))
#define PCI_DEV(dev) (((dev) >> 11) & 31)
#define PCI_FN(dev) (((dev) >> 8) & 7)
#define PCI_BASE_ADDR_0 0x10
#define PCI_BASE_ADDR_5 0x24
static u32 addr_cells[3], data_cells[3];
static char *get_property(phandle_t host, const char *name, int *len)
{
    if (host < 1 || host > 3)
        return NULL;
    *len = sizeof(u32);
    if (!strcmp(name, OB_PCI_CFG_ADDR_PROP))
        return (char *)&addr_cells[host - 1];
    if (!strcmp(name, OB_PCI_CFG_DATA_PROP))
        return (char *)&data_cells[host - 1];
    return NULL;
}
''' + "\n".join(extract(header, name) for name in (
    "static inline uint32_t pci_config_read32_at(",
    "static inline uint32_t pci_config_read32("
)) + "\n" + "\n".join(extract(src, name) for name in (
    "static int pci_read_bar_for_node(",
    "static int pci_resolve_map_address("
)) + r'''
int main(void)
{
    static const u32 addr[] = { 0xf2800000, 0xf0800000, 0xf4800000 };
    static const u32 data[] = { 0xf2c00000, 0xf0c00000, 0xf4c00000 };
    const ucell hi = (MEMORY_SPACE_32 << 24) | (0x10 << 11) | 0x10;
    uint32_t ba;
    int space, i;
    for (i = 0; i < 3; ++i) {
        addr_cells[i] = __be32_to_cpu(addr[i]);
        data_cells[i] = __be32_to_cpu(data[i]);
    }
    for (i = 0; i < 3; ++i) {
        response = 0x90000000 + i * 0x100000;
        assert(!pci_resolve_map_address(i + 1, 0x100, 0, hi, &space, &ba));
        assert(ba == response + 0x100 && space == MEMORY_SPACE_32);
        assert(last_addr == addr[i] && last_data == data[i]);
        assert(last_selector == (PCI_ADDR(0, 0x10, 0) | 0x10));
        assert(arch == &main_root);
    }
    assert(reads == 3 && writes == 3);
    assert(pci_resolve_map_address(4, 0, 0, hi, &space, &ba) < 0);
    assert(reads == 3 && writes == 3);
    assert(!pci_resolve_map_address(2, 0x90001000, 0,
                                    hi | IS_NOT_RELOCATABLE, &space, &ba));
    assert(ba == 0x90001000 && reads == 3 && writes == 3);
    response = 0xffffffffU;
    assert(pci_resolve_map_address(2, 0, 0, hi, &space, &ba) < 0);
    assert(last_addr == addr[1] && last_data == data[1]);
    response = 0x1001;
    assert(!pci_resolve_map_address(3, 4, 0, (IO_SPACE << 24) | 0x10,
                                    &space, &ba));
    assert(ba == 0x1004 && space == IO_SPACE && last_addr == addr[2]);
    assert(arch == &main_root);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="openbios-uninorth-map-") as tmp:
    source = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    source.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                         "-I", str(root / "include"), str(source),
                         "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
print("UniNorth per-root relocatable BAR resolution: passed")
