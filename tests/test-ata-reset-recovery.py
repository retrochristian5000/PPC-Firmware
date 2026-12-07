#!/usr/bin/env python3
"""Exercise the production ATA software-reset sequence against a mock bus."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = Path(os.environ.get("OPENBIOS_IDE_SOURCE", root / "drivers/ide.c")).read_text()
start = src.index("static void\nob_ide_software_reset(")
end = src.index("\n/*", start)

harness = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
typedef uint8_t u8;
typedef uint32_t u32;
#include "ide.h"

static unsigned now, asserted_at, released_at, controls, master_polls;
static unsigned slave_selections, final_selections;
static bool asserted;

static void udelay(unsigned us) { now += us; }
static inline void mdelay(unsigned ms) { udelay(ms * 1000); }

static void check_recovery(void)
{
    assert(!asserted && controls == 2);
    assert(now - released_at >= 2000 && "ATA recovery window was skipped");
}

static void ob_ide_pio_writeb(struct ide_drive *drive, unsigned reg, u8 val)
{
    if (reg == IDEREG_CURRENT) {
        check_recovery();
        assert(val == IDEHEAD_DEV1 && drive->channel->drives[1].present);
        ++slave_selections;
        return;
    }
    assert(reg == IDEREG_CONTROL);
    if (++controls == 1) {
        assert(val == (IDECON_NIEN | IDECON_SRST));
        asserted_at = now;
        asserted = true;
    } else {
        assert(controls == 2 && val == IDECON_NIEN && asserted);
        assert(now - asserted_at >= 5);
        released_at = now;
        asserted = false;
    }
}

static void ob_ide_400ns_delay(struct ide_drive *drive)
{
    assert(drive->channel);
    if (!asserted) {
        check_recovery();
    }
    udelay(1);
}

static int ob_ide_wait_stat(struct ide_drive *drive, u8 expected, u8 bad,
                           u8 *status)
{
    check_recovery();
    assert(drive->channel->drives[0].present && !expected);
    assert(bad == BUSY_STAT && !status);
    ++master_polls;
    return 0;
}

static unsigned char ob_ide_pio_readb(struct ide_drive *drive, unsigned reg)
{
    check_recovery();
    assert(drive->channel->drives[1].present && slave_selections);
    assert(reg == IDEREG_SECTOR || reg == IDEREG_NSECTOR);
    return 1;
}

static int ob_ide_select_drive(struct ide_drive *drive)
{
    check_recovery();
    assert(drive->channel->selected == -1);
    ++final_selections;
    return 0;
}
''' + src[start:end] + r'''
static void check(bool master, bool slave)
{
    struct ide_channel chan = { 0 };
    struct ide_drive *selected = &chan.drives[master ? 0 : 1];
    selected->channel = &chan;
    chan.drives[0].present = master;
    chan.drives[1].present = slave;
    chan.selected = selected - chan.drives;
    now = asserted_at = released_at = controls = master_polls = 0;
    slave_selections = final_selections = 0;
    asserted = false;

    ob_ide_software_reset(selected);

    assert(!asserted && controls == 2 && final_selections == 1);
    assert(master_polls == (unsigned)master);
    assert(slave_selections == (unsigned)slave);
}

int main(void)
{
    check(true, false);
    check(false, true);
    check(true, true);
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="openbios-ata-reset-") as tmp:
    source = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    source.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                         "-I", str(root / "drivers"), str(source),
                         "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

print("ATA SRST hold, recovery time and drive selection: passed")
