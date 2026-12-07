#!/usr/bin/env python3
"""Compile the actual OFMEM map/unmap entry points with recording stubs."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "libopenbios/ofmem_common.c").read_text()
start = source.index("static int ofmem_page_span(")
end = source.index("ucell ofmem_map_io(", start)

harness = r'''
#include <assert.h>
#include <stdint.h>
#ifdef CELL64
typedef uint64_t ucell;
#else
typedef uint32_t ucell;
#endif
typedef uint64_t phys_addr_t;
#define PAGE_SIZE 4096U
#define OFMEM_TRACE(...) ((void)0)
static unsigned maps, unmaps, hardware_maps;
static ucell mapped_virt, mapped_size, mapped_mode;
static phys_addr_t mapped_phys;
static ucell ofmem_arch_default_translation_mode(phys_addr_t phys)
{
    (void)phys;
    return 2;
}
static int ofmem_map_page_range(phys_addr_t phys, ucell virt,
                               ucell size, ucell mode)
{
    maps++;
    mapped_phys = phys;
    mapped_virt = virt;
    mapped_size = size;
    mapped_mode = mode;
    return 0;
}
static void ofmem_arch_map_pages(phys_addr_t phys, ucell virt,
                                ucell size, ucell mode)
{
    assert(phys == mapped_phys && virt == mapped_virt &&
           size == mapped_size && mode == mapped_mode);
    hardware_maps++;
}
static int unmap_page_range(ucell virt, ucell size)
{
    unmaps++;
    mapped_virt = virt;
    mapped_size = size;
    return 0;
}
''' + source[start:end] + r'''
int main(void)
{
    const ucell max = (ucell)-1;
    const phys_addr_t high = UINT64_C(0x100000000);

    assert(ofmem_map(0x3f00, 0x1f00, 0x200, 2) == 0);
    assert(mapped_phys == 0x3000 && mapped_virt == 0x1000 &&
           mapped_size == 0x2000 && mapped_mode == 2);
    assert(ofmem_unmap(0x1f00, 0x200) == 0);
    assert(mapped_virt == 0x1000 && mapped_size == 0x2000);
    assert(ofmem_map(high + 0x100, 0x1100, 1, (ucell)-1) == 0);
    assert(mapped_phys == high && mapped_virt == 0x1000 &&
           mapped_size == 0x1000 && mapped_mode == 2);
    assert(ofmem_map(0x4000, 0x2000, 0x1000, 2) == 0);
    assert(mapped_size == 0x1000);
    assert(ofmem_map(0x4fff, max, 1, 2) == 0);
    assert(mapped_virt == (max & ~(ucell)0xfff) && mapped_size == 0x1000);
    assert(ofmem_unmap(max, 1) == 0);
    assert(mapped_size == 0x1000);
    assert(ofmem_map(0x4000, 0x2100, 1, 2) == -1);
    assert(ofmem_map(0x4fff, max, 2, 2) == -1);
    assert(ofmem_unmap(max, 2) == -1);
    assert(ofmem_unmap(0, max) == -1);
    assert(ofmem_map(UINT64_MAX - 0xfff, 0x1000, 0x2000, 2) == -1);
    assert(ofmem_map(1, 2, 0, 2) == 0);
    assert(ofmem_unmap(1, 0) == 0);
    assert(maps == 4 && hardware_maps == 4 && unmaps == 2);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="ofmem-page-span-") as directory:
    src = Path(directory) / "span.c"
    exe = Path(directory) / "span"
    src.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    for flags in ([], ["-DCELL64"]):
        subprocess.run(cc + ["-std=c99", "-Wall", "-Wextra",
                             "-Werror", "-Wno-sign-compare"] + flags +
                       [str(src), "-o", str(exe)], check=True)
        subprocess.run([str(exe)], check=True)

print("OFMEM page spans: passed (32-bit and 64-bit cells)")
