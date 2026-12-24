#!/usr/bin/env python3
"""Exercise real OpenBIOS PCI discovery and KeyLargo USB identity gates."""
import os
from pathlib import Path
import re
import shlex
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
database = (ROOT / "drivers/pci_database.c").read_text()
header = (ROOT / "drivers/pci_database.h").read_text()
macio = (ROOT / "drivers/macio.c").read_text()
callbacks = re.findall(r"extern int (\w+)\s*\(const pci_config_t \*config\);", header)
stubs = "\n".join(
    f"int {name}(const pci_config_t *config) {{ (void)config; return 0; }}"
    for name in callbacks
)
main = r'''
#include <assert.h>
static void check(uint16_t product, const char *compatible)
{
    const pci_dev_t *dev = pci_find_device(0x0c, 3, 0x10, 0x106b, product);
    assert(dev && dev->vendor == 0x106b && dev->product == product);
    assert(!strcmp(dev->name, "usb") && !strcmp(dev->type, "usb"));
    assert(dev->config_cb == usb_ohci_config_cb);
    assert(dev->acells == 1 && dev->scells == 0 && dev->icells == 0);
    assert(!strcmp(dev->compat, compatible));
    const char *class = dev->compat + strlen(dev->compat) + 1;
    assert(!strcmp(class, "pciclass,0c0310"));
    free((void *)dev);
}
int main(void)
{
    check(0x003f, "pci106b,3f");
    check(0x0019, "pci106b,19");
    assert(!pci_find_device(0x0c, 3, 0x20, 0x106b, 0x0019));
    assert(!pci_find_device(0x0c, 3, 0x10, 0x1234, 0x0019));
    assert(!pci_find_device(0x0c, 3, 0x10, 0x106b, 0x1234));
    puts("Five PCI discovery/driver binding cases passed");
}
'''
with tempfile.TemporaryDirectory(prefix="sawtooth-usb-") as tmp:
    work = Path(tmp)
    for name, content in {
        "config.h": "#define CONFIG_QEMU 1\n",
        "libopenbios/bindings.h": "#include <stdint.h>\n#include <stdlib.h>\n#include <string.h>\n#include <stdio.h>\ntypedef uint32_t u32;\n#define printk printf\n",
        "libc/vsprintf.h": "",
    }.items():
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)
    probe = work / "database.c"
    probe.write_text(database + "\n" + stubs + main)
    cc = shlex.split(os.environ.get("CC", "cc"))
    cmd = cc + ["-std=gnu11", "-I", str(work), "-I", str(ROOT / "include"),
                "-I", str(ROOT / "drivers")]
    exe = work / "test"
    subprocess.run(cmd + [str(probe), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)

    start = macio.index("static int ob_unin_is_keylargo_usb(")
    end = macio.index("static int macio_nvram_shift", start)
    helpers = macio[start:end]
    harness = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "drivers/pci.h"
typedef unsigned phandle_t;
static int sawtooth;
static unsigned id[3], vendor[3], class_code[3];
static unsigned clock_hits, alias_hits;
static int is_powermac3_1(void) { return sawtooth; }
static phandle_t find_dev(const char *path)
{
    if (!strcmp(path, "/aliases")) return 10;
    if (!strcmp(path, "/pci@f2000000/pci-bridge@d/usb@8")) return id[1] ? 1 : 0;
    if (!strcmp(path, "/pci@f2000000/pci-bridge@d/usb@9")) return id[2] ? 2 : 0;
    return 0;
}
static uint32_t get_int_property(phandle_t node, const char *name, void *len)
{
    (void)len;
    assert(node > 0 && node < 3);
    if (!strcmp(name, "vendor-id")) return vendor[node];
    if (!strcmp(name, "device-id")) return id[node];
    if (!strcmp(name, "class-code")) return class_code[node];
    assert(0);
    return 0;
}
static void set_property(phandle_t node, const char *name, const char *data, size_t n)
{
    assert(n == strlen(data) + 1);
    if (!strcmp(name, "AAPL,clock-id")) {
        assert(node == 1 || node == 2);
        assert(!strcmp(data, node == 1 ? "usb0u048" : "usb1u148"));
        clock_hits |= 1 << node;
    } else {
        assert(node == 10);
        if (!strcmp(name, "usb0") || !strcmp(name, "usb1")) {
            assert(strstr(data, !strcmp(name, "usb0") ? "usb@8" : "usb@9"));
            alias_hits |= 1 << (!strcmp(name, "usb0") ? 1 : 2);
        }
    }
}
'''
    main = r'''
int main(void)
{
    const unsigned ids[] = {0, 0x0019, 0x003f, 0x1234};
    unsigned checks = 0;
    for (sawtooth = 0; sawtooth <= 1; ++sawtooth)
      for (unsigned a = 0; a < 4; ++a)
        for (unsigned b = 0; b < 4; ++b)
          for (unsigned v = 0; v < 4; ++v)
            for (unsigned c = 0; c < 4; ++c) {
                id[1] = ids[a]; id[2] = ids[b];
                vendor[1] = v & 1 ? 0x106b : 0x1234;
                vendor[2] = v & 2 ? 0x106b : 0x1234;
                class_code[1] = c & 1 ? 0x0c0310 : 0x0c0320;
                class_code[2] = c & 2 ? 0x0c0310 : 0x0c0320;
                unsigned expected = 0;
                if (sawtooth && a == 1 && (v & 1) && (c & 1)) expected |= 2;
                if (sawtooth && b == 1 && (v & 2) && (c & 2)) expected |= 4;
                clock_hits = alias_hits = 0;
                ob_unin_set_sawtooth_usb_clock_ids();
                ob_unin_set_sawtooth_aliases();
                assert(clock_hits == expected && alias_hits == expected);
                ++checks;
            }
    printf("%u KeyLargo node identity/clock/alias cases passed\n", checks);
}
'''
    probe.write_text(harness + helpers + main)
    subprocess.run(cmd + ["-Wall", "-Wextra", "-Werror", str(probe), "-o", str(exe)],
                   check=True)
    subprocess.run([str(exe)], check=True)
