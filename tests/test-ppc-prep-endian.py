#!/usr/bin/env python3
"""Run the actual PReP loader against a byte-stream and OF stack fixture."""
from pathlib import Path
import os
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "libopenbios/prep_load.c").read_text()
body = source[source.index("#define PREP_BLOCK_SIZE"):source.index("\nint\nis_prep")]
header = (root / "include/libopenbios/prep_load.h").read_text()
limit = next(line for line in header.splitlines() if line.startswith("#define PPC_BOOT_LOAD_SIZE"))
harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uintptr_t ucell;
typedef uint64_t ducell;
typedef int ihandle_t;
typedef int xt_t;
#define LOADER_NOT_SUPPORT 0xbadf11e
#define BOOT_WARN(...) ((void)0)
static unsigned char medium[2048], memory[2049];
static uint32_t medium_size, pos, partial_limit;
static uint64_t partition;
static int method, open_failure, seek_failure, read_failure, calls, closes, flushes, valid;
static ucell stack, entry, file_size, file_type, param;
static xt_t find_ih_method(const char *name, ihandle_t dev) {
    assert(!strcmp(name, "prep-boot-size") && dev == 42);
    return method;
}
static void call_package(xt_t xt, ihandle_t dev) { assert(xt == 1 && dev == 42); }
static ducell DPOP(void) { return partition; }
static int open_ih(ihandle_t dev) { assert(dev == 42); return open_failure ? -1 : 1; }
static void close_io(int fd) { assert(fd == 1); closes++; }
static int seek_io(int fd, long long offset) {
    assert(fd == 1);
    if (seek_failure == 1 || (seek_failure == 2 && offset == 0)) return -1;
    pos = offset;
    return 0;
}
static int read_io(int fd, void *buf, size_t amount) {
    assert(fd == 1);
    calls++;
    if (read_failure && pos != 512 && calls > 1) return read_failure == 1 ? 0 : -1;
    if (pos >= medium_size) return 0;
    if (amount > medium_size - pos) amount = medium_size - pos;
    if (calls > 1 && partial_limit && amount > partial_limit) amount = partial_limit;
    memcpy(buf, medium + pos, amount);
    pos += amount;
    return (int)amount;
}
static void fword(const char *word) { assert(!strcmp(word, "load-base")); stack = (ucell)memory; }
static ucell POP(void) { return stack; }
static void PUSH(ucell value) { stack = value; }
static void *cell2pointer(ucell value) { return (void *)value; }
static void feval(const char *word) {
    if (!strcmp(word, "0 state-valid !")) valid = 0;
    else if (!strcmp(word, "0 load-state >ls.entry !")) entry = 0;
    else if (!strcmp(word, "0 load-state >ls.file-size !")) file_size = 0;
    else if (!strcmp(word, "0 load-state >ls.file-type !")) file_type = 0;
    else if (!strcmp(word, "0 load-state >ls.param !")) param = 0;
    else if (!strcmp(word, "load-state >ls.entry !")) entry = stack;
    else if (!strcmp(word, "load-state >ls.file-size !")) file_size = stack;
    else if (!strcmp(word, "prep load-state >ls.file-type !")) file_type = 0x13;
    else abort();
}
static void flush_icache_range(char *start, char *stop) {
    assert(start == (char *)memory && stop == (char *)memory + 1537);
    flushes++;
}
''' + "\n" + limit + "\n" + body + r'''
static void put_le(unsigned char *p, uint32_t n) {
    for (unsigned i = 0; i < 4; i++) { p[i] = n & 255; n >>= 8; }
}
static void fixture(unsigned flags) {
    memset(medium, 0xa5, sizeof(medium));
    memset(memory, 0xcc, sizeof(memory));
    put_le(medium + 512, 1024); put_le(medium + 516, 1537);
    medium[520] = flags;
    partition = sizeof(medium); medium_size = sizeof(medium); method = 1;
    open_failure = seek_failure = read_failure = pos = calls = closes = flushes = 0;
    partial_limit = 0;
    entry = file_size = file_type = param = 123; valid = 1;
}
static void rejected(void) {
    assert(prep_load(42) == -1);
    assert(!valid && !entry && !file_size && !file_type && !param && !flushes);
    assert(closes == !open_failure);
}
static void successful(void) {
    assert(prep_load(42) == 0);
    assert(!valid && file_type == 0x13 && file_size == 1537 && !param);
    assert(entry == (ucell)(memory + 1024) && flushes == 1 && closes == 1);
    assert(!memcmp(medium, memory, 1537) && memory[1537] == 0xcc);
}
int main(void) {
    for (unsigned flags = 0; flags < 256; flags++) {
        fixture(flags);
        if ((flags & 0xc0) == 0xc0) rejected(); else successful();
    }
    for (unsigned chunk = 1; chunk <= 512; chunk++) {
        fixture(0x80); partial_limit = chunk; successful();
    }
    const uint32_t bad_sizes[] = {0, 512, 1024, 1027, 2049, 0x800001, 0xffffffff};
    for (unsigned i = 0; i < sizeof(bad_sizes)/sizeof(*bad_sizes); i++) {
        fixture(0); put_le(medium + 516, bad_sizes[i]); rejected();
    }
    fixture(0); partition = 0x1000000; put_le(medium+516, 0x800001); rejected();
    const uint32_t bad_entries[] = {0, 512, 1023, 1025, 1536, 0xffffffff};
    for (unsigned i = 0; i < sizeof(bad_entries)/sizeof(*bad_entries); i++) {
        fixture(0); put_le(medium + 512, bad_entries[i]); rejected();
    }
    fixture(0); medium_size = 1536; rejected();
    fixture(0); medium_size = 1023; rejected();
    fixture(0); partition = 1023; rejected();
    fixture(0); open_failure = 1; rejected();
    fixture(0); seek_failure = 1; rejected();
    fixture(0); seek_failure = 2; rejected();
    fixture(0); read_failure = 1; rejected();
    fixture(0); read_failure = 2; rejected();
    fixture(0); method = 0; assert(prep_load(42) == LOADER_NOT_SUPPORT && valid && !calls && !closes);
    fixture(0); partition = 0; assert(prep_load(42) == LOADER_NOT_SUPPORT && valid && !calls && !closes);
    puts("792 PReP flag, transfer, partition and failure cases passed");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    c = Path(d) / "prep.c"
    binary = Path(d) / "prep"
    c.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)

# The explicit partition tag, not the first sector's contents, selects the loader.
parts = (root / "packages/pc-parts.c").read_text()
assert parts.count("di->prep_partition = 1;") == 2
assert "di->prep_partition = 0;" in parts
assert '"prep-boot-size", pcparts_prep_boot_size' in parts
dispatch = (root / "libopenbios/load.c").read_text()
assert dispatch.index("if (prep_load(dev)") < dispatch.index("if (elf_load(")
init = (root / "libopenbios/initprogram.c").read_text()
assert init.index("if (is_prep(") < init.index("if (is_elf(")

# Run the actual partition open path, including the fourth primary slot
# and chained EBRs. The fixture implements the stack and disk methods only.
struct = parts[parts.index("typedef struct {"):parts.index("DECLARE_NODE")]
open_body = parts[parts.index("static inline int has_pc_valid_partition"):parts.index("/* ( block0 -- flag? ) */")]
size_body = parts[parts.index("static void\npcparts_prep_boot_size"):parts.index("/* ( pos.d -- status ) */")]
part_harness = r'''
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint32_t ucell, u32;
typedef uint64_t ducell;
typedef int phandle_t, xt_t;
#define BITS 32
#define DPRINTF(...) ((void)0)
#define __le32_to_cpu(x) (x)
#define RET(x) do { result = (x); return; } while (0)
static int result, chosen, parses, fs_probes, failed_read;
static uint64_t position, returned_size;
static unsigned char disk[16][512];
static char *my_args_copy(void) { char s[8]; snprintf(s, sizeof(s), "%d", chosen); return strdup(s); }
static void push_str(const char *s) { (void)s; }
static void PUSH(ucell x) { (void)x; }
static void PUSH_ph(phandle_t x) { (void)x; }
static void fword(const char *s) { (void)s; }
static char *pop_fstr_copy(void) { return parses++ ? strdup("") : my_args_copy(); }
static xt_t find_parent_method(const char *s) { (void)s; return 1; }
static int seek_for_test(uint64_t n) { position = n; return n/512 < 16 ? 0 : -1; }
static size_t read_for_test(void *p, size_t n) {
    if (failed_read && position == 4*512) return 0;
    assert(position % 512 == 0 && position/512 < 16);
    memcpy(p, disk[position/512], n); return n;
}
#define SEEK(x) seek_for_test(x)
#define READ(p,n) read_for_test(p,n)
static void DPUSH(ducell v) { returned_size = v; }
static void PUSH_ih(int x) { (void)x; }
static int my_parent(void) { return 1; }
static void parword(const char *s) { (void)s; fs_probes++; }
static phandle_t POP_ph(void) { return 0; }
''' + struct + open_body + size_body + r'''
static void slot(int sector, int index, unsigned char type, uint32_t start, uint32_t len) {
    unsigned char *p = disk[sector] + 446 + 16*index;
    p[4] = type;
    for (unsigned i = 0; i < 4; i++) {
        p[8+i] = start & 255; start >>= 8;
        p[12+i] = len & 255; len >>= 8;
    }
    disk[sector][510] = 0x55; disk[sector][511] = 0xaa;
}
static void open_partition(pcparts_info_t *di, int index) {
    chosen = index; parses = result = fs_probes = 0; returned_size = 0;
    pcparts_open(di); pcparts_prep_boot_size(di);
}
int main(void) {
    pcparts_info_t di = {0};
    for (int i = 0; i < 4; i++) {
        memset(disk, 0, sizeof(disk)); slot(0, i, 0x41, 1, 10);
        assert(has_pc_valid_partition(disk[0]));
        open_partition(&di, i);
        assert(result == -1 && returned_size == 5120 && di.offs_lo == 512 && !fs_probes);
        slot(0, i, 0x06, 1, 10); open_partition(&di, i);
        assert(result == -1 && !returned_size && fs_probes == 1);
    }
    for (int i = 0; i < 4; i++) {
        for (int type = 0; type < 3; type++) {
            const int extended[] = {5, 0xf, 0x85};
            memset(disk, 0, sizeof(disk)); slot(0, i, extended[type], 4, 12);
            slot(4, 0, 0x41, 1, 2); slot(4, 1, extended[type], 4, 8);
            slot(8, 0, 0x41, 1, 3);
            open_partition(&di, 4);
            assert(result == -1 && returned_size == 1024 && di.offs_lo == 5*512);
            open_partition(&di, 5);
            assert(result == -1 && returned_size == 1536 && di.offs_lo == 9*512);
            failed_read = 1; open_partition(&di, 4); failed_read = 0;
            assert(result == 0 && !returned_size);
        }
    }
    puts("44 primary and logical PReP partition cases passed");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as d:
    c = Path(d) / "parts.c"
    binary = Path(d) / "parts"
    c.write_text(part_harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(binary)], check=True)
    subprocess.run([str(binary)], check=True)
