#!/usr/bin/env python3
"""Exercise the production ATAPI retry loop with scripted device responses."""

import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
src = (ROOT / "drivers/ide.c").read_text()
start = src.index("static int\nob_ide_atapi_request_sense(")
end = src.index("/*\n * make sure drive is ready", start)

harness = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef uint8_t u8;
typedef uint32_t u32;
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
#define CONFIG_BIG_ENDIAN 1
#else
#define CONFIG_LITTLE_ENDIAN 1
#endif
#include "ide.h"

static struct atapi_command *original;
static unsigned char buffer[8];
static unsigned attempts, requests, delays, errors;
static unsigned fail_attempts;
static int sense_key, asc, fail_sense;

static int ob_ide_pio_packet(struct ide_drive *drive, struct atapi_command *cmd)
{
    assert(drive->type == ide_type_atapi);
    if (cmd->cdb[0] == ATAPI_REQ_SENSE) {
        struct request_sense *sense = (struct request_sense *)cmd->buffer;

        assert(cmd != original && cmd->buflen == 18);
        assert(cmd->data_direction == atapi_ddir_read);
        ++requests;
        if (fail_sense) {
            return 1;
        }
        sense->sense_key = sense_key;
        sense->asc = asc;
        return 0;
    }

    assert(cmd == original);
    assert(cmd->cdb[0] == ATAPI_READ_CAPACITY && cmd->cdb[6] == 0x42);
    assert(cmd->buffer == buffer && cmd->buflen == sizeof(buffer));
    assert(cmd->data_direction == atapi_ddir_read);
    if (++attempts <= fail_attempts) {
        return 1;
    }
    memset(buffer, 0x5a, sizeof(buffer));
    return 0;
}

static void udelay(unsigned us)
{
    assert(us == 1000000);
    ++delays;
}

static void ob_ide_error(struct ide_drive *drive, unsigned stat, const char *msg)
{
    assert(drive && !stat && msg);
    ++errors;
}
''' + src[start:end] + r'''
static void check(unsigned failure_count, int key, int detail, int sense_fails,
                  int expected_error, unsigned packets, unsigned sleeps)
{
    struct ide_drive drive = { .type = ide_type_atapi };
    struct atapi_command cmd = {
        .cdb = { [0] = ATAPI_READ_CAPACITY, [6] = 0x42 },
        .buffer = buffer,
        .buflen = sizeof(buffer),
        .data_direction = atapi_ddir_read,
    };

    original = &cmd;
    fail_attempts = failure_count;
    sense_key = key;
    asc = detail;
    fail_sense = sense_fails;
    attempts = requests = delays = errors = 0;
    memset(buffer, 0, sizeof(buffer));

    assert(ob_ide_atapi_packet(&drive, &cmd) == expected_error);
    assert(attempts == packets && delays == sleeps);
    assert(requests == (attempts < failure_count ? attempts : failure_count));
    assert(errors == (unsigned)expected_error);
    assert(buffer[0] == (expected_error ? 0 : 0x5a));
    assert(cmd.cdb[0] == ATAPI_READ_CAPACITY && cmd.buffer == buffer);
}

int main(void)
{
    check(0, 0, 0, 0, 0, 1, 0);                       /* Already ready */
    check(1, ATAPI_SENSE_UNIT_ATTENTION, 0x28, 0, 0, 2, 0);
    check(1, ATAPI_SENSE_UNIT_ATTENTION, 0x29, 0, 0, 2, 0);
    check(1, ATAPI_SENSE_NOT_READY, 0x04, 0, 0, 2, 1); /* Spin-up */
    check(6, ATAPI_SENSE_NOT_READY, 0x04, 0, 1, 6, 5);
    check(6, ATAPI_SENSE_UNIT_ATTENTION, 0x29, 0, 1, 6, 0);
    check(1, ATAPI_SENSE_NOT_READY, 0x3a, 0, 1, 1, 0); /* No medium */
    check(1, 0x05, 0x20, 0, 1, 1, 0);                 /* Illegal request */
    check(1, ATAPI_SENSE_NOT_READY, 0x04, 1, 1, 1, 0); /* Sense failed */
    return 0;
}
'''

with tempfile.TemporaryDirectory(prefix="openbios-atapi-retry-") as tmp:
    source = Path(tmp) / "test.c"
    binary = Path(tmp) / "test"
    source.write_text(harness)
    cc = shlex.split(os.environ.get("CC", "cc"))
    subprocess.run(cc + ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                         "-I", str(ROOT / "drivers"), str(source),
                         "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

print("ATAPI retry, original buffer, and deadline checks: passed")
