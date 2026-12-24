#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Exercise real OpenBIOS PVR selection and CPU node property publication."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
source = (ROOT / "arch/ppc/qemu/init.c").read_text()

def block(marker):
    start = source.index(marker)
    end = source.index("\n}", start) + 2
    return source[start:end]

definition = block("struct cpudef {") + ";"
init = source[source.index("static void\ncpu_generic_init("):
              source.index("#ifdef CONFIG_PPC_64BITSUPPORT", source.index("static void\ncpu_g4_init("))]
# Replace only the hardware register read, leaving the Forth property path.
pir = 'asm("mfspr %0, 1023\\n"\n        : "=r"(pir) :);'
assert init.count(pir) == 1
init = init.replace(pir, "pir = read_pir();")
table = block("static const struct cpudef ppc_defs[] = {") + ";"
lookup = block("static const struct cpudef *\nid_cpu(")
harness = r'''
#include <assert.h>
#include <stdio.h>
#include <string.h>
/* #defines only provide the values used by the mock fw_cfg reader. */
#define FW_CFG_PPC_TBFREQ 1
#define FW_CFG_PPC_CLOCKFREQ 2
#define FW_CFG_PPC_BUSFREQ 3
#define printk(...) ((void)0)
static unsigned int pvr, number, encoded, cpu_version, cpu_reg, pir_reads;
static unsigned long timer_freq;
static const char *last_string, *encoded_string, *model, *node;
static unsigned long mfpvr(void) { return pvr; }
static unsigned long read_pir(void) { ++pir_reads; return 7; }
static unsigned fw_cfg_read_i32(unsigned key) { return key; }
static void push_str(const char *s) { last_string = s; }
#define PUSH(value) (number = (value))
static void fword(const char *word)
{
    if (!strcmp(word, "device-name"))
        node = last_string;
    else if (!strcmp(word, "encode-string"))
        encoded_string = last_string;
    else if (!strcmp(word, "encode-int"))
        encoded = number;
    else if (!strcmp(word, "property")) {
        if (!strcmp(last_string, "model")) model = encoded_string;
        if (!strcmp(last_string, "reg")) cpu_reg = encoded;
        if (!strcmp(last_string, "cpu-version")) cpu_version = encoded;
    }
}
''' + definition + init + r'''
static void cpu_970_init(const struct cpudef *cpu) { (void)cpu; }
''' + table + lookup + r'''
static void check(unsigned actual, const char *expected_model,
                  const char *expected_node, int use_pir)
{
    pvr = actual;
    model = node = NULL;
    cpu_version = cpu_reg = pir_reads = 0;
    const struct cpudef *cpu = id_cpu();
    cpu->initfn(cpu);
    assert(cpu_version == pvr);
    assert(node && !strcmp(node, expected_node));
    assert(cpu->icache_size == 0x8000 && cpu->dcache_size == 0x8000);
    assert(cpu->icache_sets == 128 && cpu->dcache_sets == 128);
    assert(cpu->icache_block_size == 32 && cpu->dcache_block_size == 32);
    assert(cpu->tlb_sets == 64 && cpu->tlb_size == 128);
    if (expected_model)
        assert(model && !strcmp(model, expected_model));
    else
        assert(!model);
    assert(pir_reads == (unsigned)use_pir && cpu_reg == (use_pir ? 7U : 0U));
}
int main(void)
{
    check(0x000c0209, "MPC7400", "PowerPC,G4", 1);
    check(0x800c1104, "MPC7410", "PowerPC,74xx", 1);
    check(0x80000100, "MPC7450/7451/7441", "PowerPC,G4", 1);
    check(0x80000201, "MPC7450/7451/7441", "PowerPC,G4", 1);
    check(0x80010100, "MPC7455/7445", "PowerPC,G4", 1);
    check(0x80020100, "MPC7457/7447", "PowerPC,G4", 1);
    check(0x80030100, "MPC7447A", "PowerPC,G4", 1);
    check(0x80040100, "MPC7448/e600", "PowerPC,MPC86xx", 1);
    check(0x80040010, "MPC7448/e600", "PowerPC,MPC86xx", 1);
    check(0x00080301, NULL, "PowerPC,750", 0);
    puts("10 G4/G3 CPU node identity and PIR checks passed");
}
'''
with tempfile.TemporaryDirectory(prefix="openbios-g4-models-") as tmp:
    path = Path(tmp)
    c = path / "test.c"
    c.write_text(harness)
    exe = path / "test"
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=c99", "-Wall", "-Wextra", "-Werror", str(c),
                    "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
