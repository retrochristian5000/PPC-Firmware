#!/usr/bin/env python3
"""Compile and test the real CHRP bootinfo partition helper on the host."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "libopenbios/bootinfo_load.c").read_text(encoding="utf-8")
start = source.index("static char *\nget_partition(")
end = source.index("\nstatic char *\nget_filename(", start)
helper = source[start:end]

harness = r'''
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
''' + helper + r'''

int main(void)
{
    const char *paths[] = {
        "hd:9,\\:tbxi", "hd:12,\\:tbxi",
        "hd:123,\\System Folder\\Mac OS ROM",
        "hd:,\\:tbxi", "hd", "hd:12",
        "hd:12x,\\:tbxi", "hd:0,\\:tbxi", "hd:8,\\:tbxi"
    };
    const char *expected[] = {"9", "12", "123", "", "", "", "", "0", "8"};
    size_t i;

    for (i = 0; i < sizeof(paths) / sizeof(paths[0]); i++) {
        if (strcmp(get_partition(paths[i]), expected[i])) {
            fprintf(stderr, "partition mismatch for %s\n", paths[i]);
            return EXIT_FAILURE;
        }
    }
    return EXIT_SUCCESS;
}
'''

with tempfile.TemporaryDirectory(prefix="openbios-bootinfo-") as directory:
    source_file = Path(directory) / "partition.c"
    binary = Path(directory) / "partition"
    source_file.write_text(harness, encoding="utf-8")
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=c99", "-Wall", "-Wextra", "-Werror",
                         str(source_file), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

print("CHRP bootinfo partition substitution: passed")
