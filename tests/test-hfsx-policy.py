#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Run the actual HFS+ reader and catalog search on disposable in-memory media."""
import os
from pathlib import Path
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = root / 'fs/hfsplus'
config = r'''
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <limits.h>
#include <stddef.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
#if __BYTE_ORDER__ == __ORDER_BIG_ENDIAN__
#define CONFIG_BIG_ENDIAN 1
#else
#define CONFIG_LITTLE_ENDIAN 1
#endif
'''
harness = r'''
#include <assert.h>
#include "hfsp_record.c"
#include "os.h"
static unsigned char disk[16 * 512];
static size_t position, limit = sizeof(disk);
static int seek_failure;
int os_seek_offset(int fd, long long offset) {
    (void)fd;
    if (seek_failure || offset < 0 || (uint64_t)offset > limit)
        return -1;
    position = offset;
    return 0;
}
unsigned long os_seek(int fd, unsigned long block, int bits) {
    return os_seek_offset(fd, (long long)block << bits) ? -1UL : block;
}
unsigned long os_read(int fd, void *buf, unsigned long blocks, int bits) {
    size_t count = blocks << bits;
    (void)fd;
    if (count > limit - position)
        return 0;
    memcpy(buf, disk + position, count);
    position += count;
    return blocks;
}
static void put16(unsigned char *p, unsigned v) {
    p[0] = v >> 8; p[1] = v;
}
static void put32(unsigned char *p, uint32_t v) {
    put16(p, v >> 16); put16(p + 2, v);
}
static void medium(unsigned sig, unsigned version, unsigned mode, int binary) {
    unsigned char *vh = disk + 1024, *head = disk + 4*512, *leaf = disk + 5*512;
    memset(disk, 0, sizeof(disk));
    put16(vh, sig); put16(vh+2, version);
    put32(vh+40, 512); put32(vh+44, 16);
    put32(vh+272+4, 1024); /* catalog logical length */
    put32(vh+272+12, 2); put32(vh+272+16, 4); put32(vh+272+20, 2);
    memcpy(disk+14*512, vh, 512);
    head[8] = 1;
    put16(head+14, 1); put32(head+16, 1); /* depth/root */
    put16(head+32, 512); put16(head+34, 516);
    put32(head+36, 2); head[51] = mode;
    leaf[8] = 0xff;
    unsigned n = binary ? 3 : 2;
    put16(leaf+10, n);
    for (unsigned i=0; i<n; i++) {
        unsigned char *p = leaf + 14 + 16*i;
        put16(leaf+512-2*(i+1), 14+16*i);
        put16(p, 8); put32(p+2, 2); put16(p+6, 1);
        put16(p+8, i == 0 ? 'A' : (binary && i == 1 ? 'a' : 'b'));
        p[10] = i+1;
    }
}
static int lookup(volume *vol, const char *name) {
    hfsp_cat_key key = { .parent_cnid = 2 };
    int idx;
    UInt16 node;
    unicode_asc2uni(&key.name, name);
    key.key_length = 6 + 2*key.name.strlen;
    unsigned char *p = record_find_key(&vol->catalog, &key, &idx, &node);
    return p ? *p : 0;
}
int main(void) {
    volume vol;
    static const struct { unsigned sig, ver, cmp; int probe, opened, binary; } cases[] = {
        {0x482b,4,0,1,1,0}, {0x482b,4,0xbc,1,1,0},
        {0x4858,5,0xcf,1,1,0}, {0x4858,5,0xbc,1,1,1},
        {0x4858,5,0,1,0,0}, {0x4858,6,0xbc,0,0,0},
        {0x482b,5,0xcf,0,0,0}, {0x1234,4,0xcf,0,0,0},
    };
    for (unsigned i=0; i<sizeof(cases)/sizeof(cases[0]); i++) {
        medium(cases[i].sig,cases[i].ver,cases[i].cmp,cases[i].binary);
        assert(!!volume_probe(0,0)==cases[i].probe);
        assert((volume_open(&vol,0)==0)==cases[i].opened);
        if (cases[i].opened) {
            assert(lookup(&vol,"A")==1);
            assert(lookup(&vol,"a")== (cases[i].binary ? 2 : 1));
            assert(lookup(&vol,"B")== (cases[i].binary ? 0 : 2));
            assert(lookup(&vol,"b")== (cases[i].binary ? 3 : 2));
            assert(!lookup(&vol,"missing"));
            volume_close(&vol);
        }
    }
    medium(0x4858,5,0xbc,1);
    seek_failure=1; assert(!volume_probe(0,0)); seek_failure=0;
    limit=1025; assert(!volume_probe(0,0)); limit=sizeof(disk);
    assert(!volume_probe(0,-1)); assert(!volume_probe(0,LLONG_MAX));
    disk[14*512+1] = 0x2b; assert(volume_open(&vol,0)!=0);
    /* The wrapper identifier is permitted only for H+. */
    memset(disk,0,sizeof(disk)); put16(disk+1024,0x4244);
    put16(disk+1024+0x7c,0x482b); assert(volume_probe(0,0));
    put16(disk+1024+0x7c,0x4858); assert(!volume_probe(0,0));
    hfsp_cat_key a={.parent_cnid=0}, b={.parent_cnid=UINT32_MAX};
    assert(record_key_compare(&a,&b)>0);
    assert(record_key_compare_binary(&a,&b)>0);
    a.parent_cnid=b.parent_cnid=2;
    a.name.strlen=b.name.strlen=1; a.name.name[0]=0; b.name.name[0]=0xffff;
    assert(record_key_compare_binary(&a,&b)>0);
    a.name.name[0]=b.name.name[0]='a'; b.name.strlen=2; b.name.name[1]=0x200c;
    assert(record_key_compare_binary(&a,&b)>0);
    unsigned char malformed[8]={0}; put16(malformed,6); put16(malformed+6,256);
    assert(!record_readkey(malformed,&a));
    puts("HFS+ / HFSX: headers, catalog search, case modes, and rejected media passed");
}
'''
with tempfile.TemporaryDirectory() as d:
    work = Path(d)
    (work/'config.h').write_text(config)
    (work/'harness.c').write_text(harness)
    files = ['hfsp_volume.c','hfsp_btree.c','hfsp_blockiter.c','hfsp_unicode.c','libhfsp.c']
    command = [os.environ.get('CC','cc'), '-std=gnu11', '-fno-strict-aliasing',
               '-I'+str(work), '-I'+str(source), '-I'+str(source/'include'),
               '-I'+str(root/'fs'), '-I'+str(root/'include'), str(work/'harness.c'),
               *[str(source/f) for f in files], '-o', str(work/'test')]
    subprocess.run(command, check=True)
    subprocess.run([str(work/'test')], check=True)
assert '"Apple_HFSX"' in (root/'packages/mac-parts.c').read_text()
