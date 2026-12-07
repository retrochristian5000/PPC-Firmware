#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise APM geometry and boot extent calculations with synthetic values."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "packages/mac-parts.c").read_text()
start = source.index("static ducell\nmacparts_disk_size(")
end = source.index("/* ( open -- flag ) */", start)
helper = source[start:end]
assert "for (i = 1; i <= map_count; i++)" in source
assert "size = disk_size;" in source
assert "parnum < 1 || parnum > map_count" in source
assert "if (!macparts_boot_extent_valid(size, boot_offset, boot_size))" in source

harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stddef.h>
typedef uint32_t u32;
typedef uint64_t ducell;
typedef struct { char data[512]; } part_entry_t;
''' + helper + r'''
int main(void)
{
    assert(macparts_disk_size(100, 512) == 51200);
    assert(macparts_disk_size(100, 2048) == 204800);
    assert(macparts_disk_size(UINT32_MAX, 2048) == UINT64_C(8796093020160));
    assert(macparts_map_count_valid(399, 204800, 512));
    assert(!macparts_map_count_valid(400, 204800, 512));
    assert(macparts_map_count_valid(99, 204800, 2048));
    assert(!macparts_map_count_valid(100, 204800, 2048));
    assert(!macparts_map_count_valid(0, 204800, 512));
    assert(!macparts_map_count_valid(1, 204800, 0));
    assert(!macparts_map_count_valid(UINT32_MAX, UINT64_MAX, 512));
    assert(!macparts_map_count_valid(1, 511, 512));
    assert(macparts_boot_extent_valid(4096, 0, 4096));
    assert(macparts_boot_extent_valid(4096, 2048, 2048));
    assert(!macparts_boot_extent_valid(4096, 0, 0));
    assert(!macparts_boot_extent_valid(4096, 4097, 1));
    assert(!macparts_boot_extent_valid(4096, 2048, 2049));
    assert(!macparts_boot_extent_valid(UINT64_MAX, UINT64_MAX, 1));
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="apm-geometry-") as tmp:
    src = Path(tmp) / "test.c"
    exe = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror",
                    str(src), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
print("APM geometry and boot extent checks passed")
