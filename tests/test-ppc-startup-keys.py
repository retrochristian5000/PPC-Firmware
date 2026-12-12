#!/usr/bin/env python3
"""Compile the production raw HID startup-key classifier."""
import os
from pathlib import Path
import shlex
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / "drivers/usbhid.c").read_text()
start = source.index("typedef union {")
end = source.index("} usb_hid_keyboard_event_t;", start)
report = source[start:end + len("} usb_hid_keyboard_event_t;")]
start = source.index("static enum usb_startup_action\nusb_hid_startup_action(")
end = source.index("\n}", start) + 2
classifier = source[start:end]
harness = r'''
#include <stdint.h>
#include <assert.h>
#include "drivers/usb.h"
typedef uint8_t u8;
''' + report + classifier + r'''
int main(void)
{
    usb_hid_keyboard_event_t r = { .keys = {0x06} };
    assert(usb_hid_startup_action(&r) == USB_STARTUP_CD);
    r.modifiers = 2;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r = (usb_hid_keyboard_event_t){ .modifiers = 0x0c, .keys = {0x12, 0x09} };
    assert(usb_hid_startup_action(&r) == USB_STARTUP_OF);
    r.modifiers = 0xc0;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_OF);
    r.modifiers = 0x48;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_OF);
    r.modifiers = 4;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r.modifiers = 0x0d;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r.modifiers = 0x0c;
    r.keys[1] = 0;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r.keys[5] = 0x09;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_OF);
    r.keys[2] = 1;
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r = (usb_hid_keyboard_event_t){ .modifiers = 4 };
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    r = (usb_hid_keyboard_event_t){ .keys = {0x06, 0x07} };
    assert(usb_hid_startup_action(&r) == USB_STARTUP_NONE);
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix="openbios-startup-keys-") as tmp:
    src = Path(tmp) / "test.c"
    out = Path(tmp) / "test"
    src.write_text(harness)
    subprocess.run(shlex.split(os.environ.get("CC", "cc")) +
                   ["-std=gnu99", "-Wall", "-Wextra", "-Werror",
                    "-I", str(root / "include"), str(src), "-o", str(out)],
                   check=True)
    subprocess.run([str(out)], check=True)
print("PowerMac3,1 raw USB startup keys: passed")
