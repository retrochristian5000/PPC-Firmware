#!/usr/bin/env python3
"""Compile production IDE discovery functions with deterministic ATA/ATAPI mocks."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = Path(os.environ.get("OPENBIOS_IDE_SOURCE", root / "drivers/ide.c")).read_text()

def extract(name):
    start = src.index("static void\n" + name + "(")
    end = src.index("\n/*", start)
    return src[start:end]

harness = r'''
#include <assert.h>
#include <stdint.h>
typedef uint8_t u8;
typedef uint32_t u32;
#include "ide.h"

static int identify_fail, select_fail, identify_calls[2], resets;
static int ob_ide_identify_drive(struct ide_drive *drive)
{
    ++identify_calls[(int)drive->unit];
    return drive->unit == identify_fail;
}
static int ob_ide_select_drive(struct ide_drive *drive)
{
    return drive->unit == select_fail;
}
static void ob_ide_software_reset(struct ide_drive *drive)
{
    assert(drive->present);
    ++resets;
}
static void ob_ide_device_check(struct ide_drive *drive)
{
    drive->present = 1;
    drive->type = ide_type_unknown;
}
static unsigned char ob_ide_pio_readb(struct ide_drive *drive, unsigned reg)
{
    switch (reg) {
    case IDEREG_NSECTOR:
    case IDEREG_SECTOR: return 1;
    case IDEREG_LCYL: return drive->unit ? 0x14 : 0;
    case IDEREG_HCYL: return drive->unit ? 0xeb : 0;
    case IDEREG_STATUS: return READY_STAT;
    default: assert(0); return 0;
    }
}
''' + "\n".join(extract(name) for name in (
    "ob_ide_identify_drives", "ob_ide_device_type_check", "ob_ide_probe"
)) + r'''
static void check(int fail_select, int fail_identify)
{
    struct ide_channel chan = { 0 };
    int i;
    chan.present = 1;
    chan.selected = -1;
    identify_fail = fail_identify;
    select_fail = fail_select;
    resets = 0;
    for (i = 0; i < 2; ++i) {
        chan.drives[i].unit = i;
        chan.drives[i].channel = &chan;
        identify_calls[i] = 0;
    }
    ob_ide_probe(&chan);
    assert(resets == (fail_select < 0 ? 2 : 1));
    ob_ide_identify_drives(&chan);
    for (i = 0; i < 2; ++i) {
        int expected = i != fail_select && i != fail_identify;
        assert(!!chan.drives[i].present == expected);
        assert(identify_calls[i] == (i != fail_select));
        assert(chan.drives[i].type ==
               (expected ? (i ? ide_type_atapi : ide_type_ata) : ide_type_unknown));
    }
}
int main(void)
{
    int s, f;
    for (s = -1; s < 2; ++s)
        for (f = -1; f < 2; ++f)
            check(s, f);
    /* A post-reset selection failure must also clear provisional presence. */
    struct ide_channel chan = { 0 };
    chan.drives[0].present = 1;
    chan.drives[0].type = ide_type_unknown;
    chan.drives[0].channel = &chan;
    select_fail = 0;
    ob_ide_device_type_check(&chan.drives[0]);
    assert(!chan.drives[0].present);
    assert(chan.drives[0].type == ide_type_unknown);
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="openbios-ide-discovery-") as tmp:
    source = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    source.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                         "-I", str(root / "drivers"), str(source),
                         "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

print("IDE discovery: ATA/ATAPI selection and IDENTIFY failure matrix passed")
